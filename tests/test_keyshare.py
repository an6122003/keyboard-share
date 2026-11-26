import ctypes
import socket
import sys
import threading
import time

import pytest

from keyshare import keymap
from keyshare.capture import _WinCapture
from keyshare.inject import Injector
from keyshare.protocol import AuthError, derive_master_key, handshake
from keyshare.router import BOTH, LOCAL, REMOTE, Router

KEY = derive_master_key("correct horse battery")


# --- key map -----------------------------------------------------------------

def test_mac_and_windows_cover_the_same_keys():
    mac_only = {"fn", "kp_equal"}
    win_only = {"print_screen", "scroll_lock", "pause", "media_next",
                "media_previous", "media_play_pause"}
    assert set(keymap.MAC) - set(keymap.WIN) == mac_only
    assert set(keymap.WIN) - set(keymap.MAC) == win_only


def test_codes_round_trip():
    assert len(keymap.MAC_TO_NAME) == len(keymap.MAC), "duplicate Mac key code"
    for name in keymap.MAC:
        assert keymap.MAC_TO_NAME[keymap.MAC[name]] == name
    for name, vk in keymap.WIN.items():
        assert keymap.win_name(vk, name in keymap.WIN_EXTENDED) == name


# --- router ------------------------------------------------------------------

def press(router, *names):
    return [router.key(n, True) for n in names]


def release(router, *names):
    return [router.key(n, False) for n in names]


def test_hotkeys_switch_and_are_swallowed():
    changes = []
    r = Router(lambda mode, refused: changes.append((mode, refused)))
    r.set_connected(True)
    assert press(r, "ctrl_l", "alt_l", "2") == [(True, False), (True, False), (False, False)]
    assert r.mode == REMOTE and changes == [(REMOTE, None)]
    assert release(r, "2") == [(False, False)]
    # Ctrl/Alt were pressed locally, so they must be released locally (no stuck keys).
    assert release(r, "alt_l", "ctrl_l") == [(True, False), (True, False)]
    assert press(r, "a") == [(False, True)]
    assert release(r, "a") == [(False, True)]


def test_key_held_across_a_switch_is_released_where_it_was_pressed():
    r = Router()
    r.set_connected(True)
    r.mode = REMOTE
    assert press(r, "shift_l") == [(False, True)]
    press(r, "ctrl_r", "alt_r", "1")       # switch to local while holding shift
    assert r.mode == LOCAL
    assert release(r, "shift_l") == [(False, True)]
    assert press(r, "b") == [(True, False)]


def test_both_mode_and_autorepeat():
    r = Router()
    r.set_connected(True)
    press(r, "ctrl_l", "alt_l", "3")
    release(r, "3", "alt_l", "ctrl_l")
    assert r.mode == BOTH
    assert press(r, "x", "x", "x") == [(True, True)] * 3


def test_cannot_leave_local_when_disconnected():
    changes = []
    r = Router(lambda mode, refused: changes.append((mode, refused)))
    press(r, "ctrl_l", "alt_l", "2")
    assert r.mode == LOCAL
    assert changes == [(LOCAL, "other computer is not connected")]


def test_losing_connection_returns_keyboard_to_this_computer():
    changes = []
    r = Router(lambda mode, refused: changes.append(mode))
    r.set_connected(True)
    r.mode = REMOTE
    r.set_connected(False)
    assert r.mode == LOCAL and changes == [LOCAL]
    assert press(r, "a") == [(True, False)]


# --- encryption --------------------------------------------------------------

def _pair(server_key, client_key):
    a, b = socket.socketpair()
    result = {}

    def server():
        try:
            result["server"] = handshake(a, server_key, True, {"os": "mac"})
        except Exception as e:
            result["server"] = e

    t = threading.Thread(target=server)
    t.start()
    try:
        result["client"] = handshake(b, client_key, False, {"os": "windows"})
    except Exception as e:
        result["client"] = e
    t.join()
    return result, a, b


def test_handshake_and_messages():
    result, a, b = _pair(KEY, KEY)
    (srv, srv_peer), (cli, cli_peer) = result["server"], result["client"]
    assert srv_peer["os"] == "windows" and cli_peer["os"] == "mac"
    srv.send({"t": "key", "k": "a", "d": 1})
    assert cli.recv() == {"t": "key", "k": "a", "d": 1}
    a.close(), b.close()


def test_wrong_secret_is_rejected():
    result, a, b = _pair(KEY, derive_master_key("wrong secret!!"))
    assert isinstance(result["server"], AuthError)
    assert isinstance(result["client"], AuthError)
    a.close(), b.close()


def test_tampered_or_replayed_frames_are_rejected():
    result, a, b = _pair(KEY, KEY)
    srv, cli = result["server"][0], result["client"][0]
    sent = []

    class Tap:
        def sendall(self, data):
            sent.append(data)
            a.sendall(data)

    srv.sock = Tap()
    srv.send({"t": "key", "k": "a", "d": 1})
    cli.recv()
    a.sendall(sent[0])  # replay the same frame
    with pytest.raises(AuthError):
        cli.recv()
    a.close(), b.close()


def test_tampered_frame_is_rejected():
    result, a, b = _pair(KEY, KEY)
    cli = result["client"][0]
    frame = bytearray()

    class Tap:
        def sendall(self, data):
            frame.extend(data)

    srv = result["server"][0]
    srv.sock = Tap()
    srv.send({"t": "key", "k": "a", "d": 1})
    frame[-1] ^= 1  # flip one bit
    a.sendall(bytes(frame))
    with pytest.raises(AuthError):
        cli.recv()
    a.close(), b.close()


# --- full server <-> client over TCP (no OS keyboard hooks) ------------------

class Recorder:
    def __init__(self):
        self.events = []

    def supports(self, name):
        return name != "fn"

    def send(self, name, down):
        self.events.append((name, down))


def test_server_to_client_end_to_end(monkeypatch):
    from keyshare import client, feedback, server

    feedback.enabled = False
    monkeypatch.setattr(server, "THIS_OS", "mac")
    monkeypatch.setattr(client, "THIS_OS", "windows")

    srv = server.Server(KEY, 0, swap_cmd_ctrl=True)
    listen = socket.create_server(("127.0.0.1", 0))
    port = listen.getsockname()[1]
    threading.Thread(target=lambda: srv._accept(*listen.accept()), daemon=True).start()

    rec = Recorder()
    injector = Injector(rec)
    threading.Thread(target=client.run_client, args=("127.0.0.1", port, KEY, injector),
                     daemon=True).start()

    deadline = time.time() + 5
    while srv.session is None and time.time() < deadline:
        time.sleep(0.05)
    assert srv.session is not None, "client never connected"

    # Switch to the other computer and type Cmd+C (should arrive as Ctrl+C on Windows).
    for name, down in [("ctrl_l", True), ("alt_l", True), ("2", True), ("2", False),
                       ("alt_l", False), ("ctrl_l", False),
                       ("meta_l", True), ("c", True), ("c", False),
                       ("shift_l", True)]:
        srv.on_key(name, down)

    deadline = time.time() + 5
    while len(rec.events) < 4 and time.time() < deadline:
        time.sleep(0.05)
    assert rec.events == [("ctrl_l", True), ("c", True), ("c", False), ("shift_l", True)]

    # Dropping the connection releases held keys on the client and returns the
    # keyboard to the server computer.
    srv.session.close("test")
    deadline = time.time() + 5
    while len(rec.events) < 6 and time.time() < deadline:
        time.sleep(0.05)
    assert rec.events[4:] == [("shift_l", False), ("ctrl_l", False)]
    assert srv.router.mode == LOCAL
    listen.close()


# --- Windows hook filter (simulated) -----------------------------------------

class _Suppressed(Exception):
    pass


class _FakeListener:
    def suppress_event(self):
        raise _Suppressed


class _Data:
    def __init__(self, vk, flags=0):
        self.vkCode, self.flags = vk, flags


def test_windows_filter_swallows_remote_keys_and_ignores_injected():
    calls = []
    cap = _WinCapture(lambda name, down: calls.append((name, down)) or name != "a")
    cap.listener = _FakeListener()
    assert cap._filter(0x100, _Data(0x42)) is False                    # 'b' stays local
    with pytest.raises(_Suppressed):
        cap._filter(0x100, _Data(0x41))                                # 'a' swallowed
    assert cap._filter(0x101, _Data(0x41, flags=0x10)) is True         # injected: ignored
    cap._filter(0x104, _Data(0x0D, flags=0x01))                        # numpad Enter
    assert calls == [("b", True), ("a", True), ("kp_enter", True)]


def test_windows_sendinput_struct(monkeypatch):
    from keyshare import inject

    sent = []

    class FakeUser32:
        class _F:
            def __init__(self, fn):
                self.fn = fn

            def __call__(self, *a):
                return self.fn(*a)

        def __init__(self):
            self.MapVirtualKeyW = self._F(lambda vk, kind: 0x1D)
            self.SendInput = self._F(lambda n, ref, size: sent.append((ref._obj, size)) or 1)

    monkeypatch.setattr(ctypes, "WinDLL", lambda *a, **k: FakeUser32(), raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 0, raising=False)
    backend = inject._WinBackend()
    backend.send("ctrl_r", False)
    event, size = sent[0]
    assert size == ctypes.sizeof(event) == (40 if sys.maxsize > 2**32 else 28)
    assert event.type == 1 and event.u.ki.wVk == 0xA3
    assert event.u.ki.dwFlags == 0x0002 | 0x0001  # key up + extended


# --- macOS pieces that don't need permissions --------------------------------

@pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")
def test_mac_modifier_flags():
    from keyshare.capture import _MacCapture

    calls = []
    cap = _MacCapture(lambda name, down: calls.append((name, down)) or True)
    cap._modifier(0x38, 0x00020002)             # left shift down
    cap._modifier(0x3C, 0x00020006)             # right shift down (left still held)
    cap._modifier(0x38, 0x00020004)             # left shift up
    cap._modifier(0x3C, 0x00000000)             # right shift up
    assert calls == [("shift_l", True), ("shift_r", True), ("shift_l", False), ("shift_r", False)]

    # A keyboard that never reports left/right bits: releasing frees both sides.
    calls.clear()
    cap = _MacCapture(lambda name, down: calls.append((name, down)) or True)
    cap._modifier(0x37, 0x00100000)             # cmd down
    cap._modifier(0x37, 0x00000000)             # cmd up
    assert calls == [("meta_l", True), ("meta_l", False), ("meta_r", False)]


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")
def test_mac_injector_builds_correct_events(monkeypatch):
    import Quartz

    from keyshare.inject import _MacBackend

    b = _MacBackend()
    for name in keymap.WIN:
        if name not in ("caps_lock", "print_screen", "scroll_lock", "pause"):
            assert b.supports(name), name
    assert not b.supports("fn")

    posted = []
    monkeypatch.setattr(Quartz, "CGEventPost", lambda tap, ev: posted.append(ev))
    b.send("meta_l", True)
    b.send("c", True)
    b.send("meta_l", False)
    b.send("volume_up", True)
    code = lambda ev: Quartz.CGEventGetIntegerValueField(ev, Quartz.kCGKeyboardEventKeycode)
    assert [code(e) for e in posted[:3]] == [0x37, 0x08, 0x37]
    assert Quartz.CGEventGetFlags(posted[1]) & Quartz.kCGEventFlagMaskCommand  # Cmd+C
    assert not Quartz.CGEventGetFlags(posted[2]) & Quartz.kCGEventFlagMaskCommand
    assert Quartz.CGEventGetType(posted[3]) == 14  # system-defined media event
