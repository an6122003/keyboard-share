"""Types the keys received from the other computer."""

import sys

from .keymap import MAC, WIN, WIN_EXTENDED
from .system import log


class Injector:
    """Remembers which keys are down so they can all be released on disconnect."""

    def __init__(self, backend):
        self._backend = backend
        self._pressed = []

    def key(self, name, down):
        if not self._backend.supports(name):
            return
        if down and name not in self._pressed:
            self._pressed.append(name)
        elif not down and name in self._pressed:
            self._pressed.remove(name)
        self._backend.send(name, down)

    def release_all(self):
        for name in reversed(self._pressed):
            self._backend.send(name, False)
        self._pressed.clear()


def make_injector(dry_run=False):
    if dry_run:
        return Injector(_PrintBackend())
    if sys.platform == "darwin":
        return Injector(_MacBackend())
    if sys.platform == "win32":
        return Injector(_WinBackend())
    raise SystemExit("Receiving keys is only supported on macOS and Windows.")


class _PrintBackend:
    def supports(self, name):
        return True

    def send(self, name, down):
        print(f"  {'down' if down else 'up  '}  {name}", flush=True)


class _MacBackend:
    # modifier -> generic flag | left/right device bit, set on every event we post
    _MODIFIER_FLAGS = {
        "shift_l": 0x20000 | 0x02, "shift_r": 0x20000 | 0x04,
        "ctrl_l": 0x40000 | 0x01, "ctrl_r": 0x40000 | 0x2000,
        "alt_l": 0x80000 | 0x20, "alt_r": 0x80000 | 0x40,
        "meta_l": 0x100000 | 0x08, "meta_r": 0x100000 | 0x10,
    }
    # Volume/media keys are "system defined" events on macOS (NX_KEYTYPE_*).
    _MEDIA = {"volume_up": 0, "volume_down": 1, "volume_mute": 7,
              "media_play_pause": 16, "media_next": 17, "media_previous": 18}
    _UNSUPPORTED = {"fn", "caps_lock"}  # macOS won't let software toggle these

    def __init__(self):
        import Quartz

        self.Q = Quartz
        self._held_modifiers = set()

    def supports(self, name):
        return (name in MAC or name in self._MEDIA) and name not in self._UNSUPPORTED

    def send(self, name, down):
        Q = self.Q
        if name in self._MEDIA:
            Q.CGEventPost(Q.kCGHIDEventTap, self._media_event(self._MEDIA[name], down))
            return
        if name in self._MODIFIER_FLAGS:
            (self._held_modifiers.add if down else self._held_modifiers.discard)(name)
        flags = 0
        for held in self._held_modifiers:
            flags |= self._MODIFIER_FLAGS[held]
        event = Q.CGEventCreateKeyboardEvent(None, MAC[name], down)
        Q.CGEventSetFlags(event, flags)
        Q.CGEventPost(Q.kCGHIDEventTap, event)

    @staticmethod
    def _media_event(key_type, down):
        from AppKit import NSEvent, NSEventTypeSystemDefined

        state = 0xA if down else 0xB
        return NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            NSEventTypeSystemDefined, (0, 0), state << 8, 0, 0, None, 8,
            (key_type << 16) | (state << 8), -1).CGEvent()


class _WinBackend:
    def __init__(self):
        import ctypes

        # Fixed-width types matching the Win32 headers (WORD=16, DWORD/LONG=32 bit).
        WORD, DWORD, LONG, ULONG_PTR = (ctypes.c_uint16, ctypes.c_uint32,
                                        ctypes.c_int32, ctypes.c_size_t)

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", WORD), ("wScan", WORD), ("dwFlags", DWORD),
                        ("time", DWORD), ("dwExtraInfo", ULONG_PTR)]

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [("dx", LONG), ("dy", LONG), ("mouseData", DWORD),
                        ("dwFlags", DWORD), ("time", DWORD), ("dwExtraInfo", ULONG_PTR)]

        class HARDWAREINPUT(ctypes.Structure):
            _fields_ = [("uMsg", DWORD), ("wParamL", WORD), ("wParamH", WORD)]

        class _U(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", DWORD), ("u", _U)]

        self._ctypes = ctypes
        self._INPUT = INPUT
        self._KEYBDINPUT = KEYBDINPUT
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._user32.MapVirtualKeyW.argtypes = (ctypes.c_uint, ctypes.c_uint)
        self._user32.MapVirtualKeyW.restype = ctypes.c_uint
        self._user32.SendInput.argtypes = (ctypes.c_uint, ctypes.c_void_p, ctypes.c_int)
        self._user32.SendInput.restype = ctypes.c_uint

    def supports(self, name):
        return name in WIN

    def send(self, name, down):
        vk = WIN[name]
        scan = self._user32.MapVirtualKeyW(vk, 0) & 0xFF  # MAPVK_VK_TO_VSC
        flags = 0 if down else 0x0002                      # KEYEVENTF_KEYUP
        if name in WIN_EXTENDED:
            flags |= 0x0001                                # KEYEVENTF_EXTENDEDKEY
        event = self._INPUT(type=1)                        # INPUT_KEYBOARD
        event.u.ki = self._KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
        if self._user32.SendInput(1, self._ctypes.byref(event), self._ctypes.sizeof(event)) != 1:
            log(f"Windows refused key {name} (error {self._ctypes.get_last_error()}); "
                "an admin window may be focused.")
