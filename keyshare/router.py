"""Decides which computer each keystroke goes to.

Modes:
    local   - keys go to this computer only (normal)
    remote  - keys go to the other computer only
    both    - keys go to both computers at the same time

Hotkeys (Ctrl+Alt on Windows, Ctrl+Option on Mac):
    Ctrl+Alt+1  -> local
    Ctrl+Alt+2  -> remote
    Ctrl+Alt+3  -> both

A key's release always goes wherever its press went. Without that, switching
modes while holding a key (e.g. the Ctrl+Alt of the hotkey itself) would leave
that key stuck down on one of the computers.
"""

import threading

LOCAL, REMOTE, BOTH = "local", "remote", "both"
HOTKEYS = {"1": LOCAL, "2": REMOTE, "3": BOTH}

_NOWHERE = (False, False)
_LOCAL_ONLY = (True, False)


class Router:
    def __init__(self, on_mode_change=None):
        self.mode = LOCAL
        self.connected = False
        self._held = {}  # key name -> (to_local, to_remote) chosen at press time
        self._lock = threading.Lock()
        # on_mode_change(mode, refused): refused is a reason string when a
        # hotkey couldn't switch, else None.
        self._on_mode_change = on_mode_change or (lambda mode, refused: None)

    def key(self, name, down):
        """Return (to_local, to_remote) for one key press or release."""
        notify = None
        with self._lock:
            if not down:
                # Keys pressed before we started are released locally.
                return self._held.pop(name, _LOCAL_ONLY)
            if name in self._held:  # auto-repeat while held
                return self._held[name]

            wanted = self._hotkey(name)
            if wanted:
                self._held[name] = _NOWHERE  # swallow the hotkey everywhere
                if wanted != LOCAL and not self.connected:
                    notify = (self.mode, "other computer is not connected")
                else:
                    self.mode = wanted
                    notify = (wanted, None)
                dest = _NOWHERE
            else:
                dest = self._destination()
                self._held[name] = dest

        if notify:
            self._on_mode_change(*notify)
        return dest

    def set_connected(self, connected):
        notify = None
        with self._lock:
            self.connected = connected
            if not connected and self.mode != LOCAL:
                self.mode = LOCAL
                notify = (LOCAL, None)
        if notify:
            self._on_mode_change(*notify)

    def _hotkey(self, name):
        held = self._held
        ctrl = "ctrl_l" in held or "ctrl_r" in held
        alt = "alt_l" in held or "alt_r" in held
        return HOTKEYS.get(name) if ctrl and alt else None

    def _destination(self):
        if not self.connected or self.mode == LOCAL:
            return _LOCAL_ONLY
        if self.mode == REMOTE:
            return (False, True)
        return (True, True)
