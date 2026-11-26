"""Reads the physical keyboard and lets us swallow keys meant for the other computer.

`on_key(name, down)` is called for every key event and returns True if the
key should still reach this computer. It runs inside the OS keyboard hook, so
it must return fast (no network I/O there).
"""

import sys
import threading
import traceback

from .keymap import MAC_TO_NAME, win_name


class CaptureError(Exception):
    """The keyboard can't be read (usually a missing macOS permission)."""


def start_capture(on_key):
    """Start reading the keyboard. Returns an object with a .stop() method."""
    if sys.platform == "darwin":
        return _MacCapture(on_key).start()
    if sys.platform == "win32":
        return _WinCapture(on_key).start()
    raise CaptureError("Sending keys is only supported on macOS and Windows.")


# --- macOS -------------------------------------------------------------------

# keycode -> (left/right-specific device bit, generic modifier flag)
_MAC_MODIFIER_BITS = {
    0x38: (0x00000002, 0x00020000), 0x3C: (0x00000004, 0x00020000),  # shift
    0x3B: (0x00000001, 0x00040000), 0x3E: (0x00002000, 0x00040000),  # control
    0x3A: (0x00000020, 0x00080000), 0x3D: (0x00000040, 0x00080000),  # option
    0x37: (0x00000008, 0x00100000), 0x36: (0x00000010, 0x00100000),  # command
    0x3F: (0, 0x00800000),                                           # fn
}
_MAC_DEVICE_BITS = 0x0000207F
_MAC_SIBLING = {0x38: 0x3C, 0x3C: 0x38, 0x3B: 0x3E, 0x3E: 0x3B,
                0x3A: 0x3D, 0x3D: 0x3A, 0x37: 0x36, 0x36: 0x37}
_MAC_CAPS_LOCK = 0x39


class _MacCapture:
    """A Quartz event tap on its own thread. Returning None from the tap drops the key."""

    def __init__(self, on_key):
        import Quartz

        self.on_key = on_key
        self.Q = Quartz
        self.key_types = (Quartz.kCGEventKeyDown, Quartz.kCGEventKeyUp)
        self.has_side_bits = False  # does the keyboard report left/right modifier bits?
        self._tap = None
        self._loop = None
        self._ready = threading.Event()

    def start(self):
        threading.Thread(target=self._run, name="keyshare-tap", daemon=True).start()
        self._ready.wait(5)
        if self._tap is None:
            raise CaptureError(
                "macOS blocked keyboard access. Allow this app in System Settings > "
                "Privacy & Security > Input Monitoring and Accessibility, then restart it.")
        return self

    def stop(self):
        if self._loop is not None:
            self.Q.CFRunLoopStop(self._loop)

    def _run(self):
        Q = self.Q
        mask = (Q.CGEventMaskBit(Q.kCGEventKeyDown) | Q.CGEventMaskBit(Q.kCGEventKeyUp)
                | Q.CGEventMaskBit(Q.kCGEventFlagsChanged))
        self._tap = Q.CGEventTapCreate(Q.kCGSessionEventTap, Q.kCGHeadInsertEventTap,
                                       Q.kCGEventTapOptionDefault, mask, self._callback, None)
        if self._tap is None:
            self._ready.set()
            return
        source = Q.CFMachPortCreateRunLoopSource(None, self._tap, 0)
        self._loop = Q.CFRunLoopGetCurrent()
        Q.CFRunLoopAddSource(self._loop, source, Q.kCFRunLoopCommonModes)
        Q.CGEventTapEnable(self._tap, True)
        self._ready.set()
        Q.CFRunLoopRun()
        Q.CGEventTapEnable(self._tap, False)
        Q.CFMachPortInvalidate(self._tap)

    def _callback(self, proxy, event_type, event, refcon):
        Q = self.Q
        if event_type in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput):
            Q.CGEventTapEnable(self._tap, True)  # macOS paused us; carry on
            return event
        return self._intercept(event_type, event)

    def _intercept(self, event_type, event):
        Q = self.Q
        try:
            # Events posted by software (including our own client) carry a PID.
            if Q.CGEventGetIntegerValueField(event, Q.kCGEventSourceUnixProcessID) != 0:
                return event
            if event_type in self.key_types:
                code = Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventKeycode)
                name = MAC_TO_NAME.get(code)
                if name is None:
                    return event
                local = self.on_key(name, event_type == Q.kCGEventKeyDown)
                return event if local else None
            if event_type == Q.kCGEventFlagsChanged:
                code = Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventKeycode)
                return event if self._modifier(code, Q.CGEventGetFlags(event)) else None
        except Exception:
            traceback.print_exc()
        return event  # anything unexpected: leave the key alone

    def _modifier(self, code, flags):
        if code == _MAC_CAPS_LOCK:
            # macOS reports one event per Caps Lock toggle: treat it as a tap.
            local = self.on_key("caps_lock", True)
            self.on_key("caps_lock", False)
            return local
        bits = _MAC_MODIFIER_BITS.get(code)
        name = MAC_TO_NAME.get(code)
        if bits is None or name is None:
            return True
        device_bit, generic_bit = bits
        if flags & _MAC_DEVICE_BITS:
            self.has_side_bits = True
        if device_bit and flags & _MAC_DEVICE_BITS:
            return self.on_key(name, bool(flags & device_bit))
        down = bool(flags & generic_bit)
        local = self.on_key(name, down)
        if not down and not self.has_side_bits and code in _MAC_SIBLING:
            # Keyboard doesn't say left vs right: release both sides together.
            self.on_key(MAC_TO_NAME[_MAC_SIBLING[code]], False)
        return local


# --- Windows -----------------------------------------------------------------

_WM_KEYDOWN, _WM_KEYUP, _WM_SYSKEYDOWN, _WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
_LLKHF_EXTENDED = 0x01
_LLKHF_INJECTED = 0x10 | 0x02  # injected, or injected from lower integrity


class _WinCapture:
    def __init__(self, on_key):
        self.on_key = on_key
        self.listener = None

    def start(self):
        from pynput import keyboard

        self.listener = keyboard.Listener(win32_event_filter=self._filter)
        self.listener.start()
        self.listener.wait()
        return self.listener

    def _filter(self, msg, data):
        if data.flags & _LLKHF_INJECTED:
            return True  # typed by software (e.g. our own client): leave it
        if msg not in (_WM_KEYDOWN, _WM_KEYUP, _WM_SYSKEYDOWN, _WM_SYSKEYUP):
            return True
        name = win_name(data.vkCode, bool(data.flags & _LLKHF_EXTENDED))
        if name is None:
            return True
        try:
            local = self.on_key(name, msg in (_WM_KEYDOWN, _WM_SYSKEYDOWN))
        except Exception:
            traceback.print_exc()
            return True
        if not local:
            self.listener.suppress_event()  # raises; Windows drops the key
        return False
