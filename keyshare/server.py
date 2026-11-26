"""Runs on the computer whose keyboard you are typing on."""

import queue
import socket
import threading
import time

from . import feedback
from .capture import start_capture
from .keymap import CMD_CTRL_SWAP
from .protocol import ProtocolError, handshake
from .router import BOTH, LOCAL, REMOTE, Router
from .system import THIS_OS, lan_ip, log

PING_EVERY = 2.0
DEAD_AFTER = 6.0


class Session:
    """One connected client. Sends from a queue so the keyboard hook never blocks."""

    def __init__(self, channel, peer, on_closed):
        self.channel = channel
        self.peer_os = peer.get("os", "?")
        self.peer_name = peer.get("name", "?")
        self._on_closed = on_closed
        self._queue = queue.Queue()
        self._last_pong = time.monotonic()
        self._closed = threading.Event()
        threading.Thread(target=self._writer, daemon=True).start()
        threading.Thread(target=self._reader, daemon=True).start()

    def send_key(self, name, down):
        self._queue.put({"t": "key", "k": name, "d": 1 if down else 0})

    def close(self, reason):
        if self._closed.is_set():
            return
        self._closed.set()
        try:
            self.channel.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.channel.sock.close()
        self._on_closed(self, reason)

    def _writer(self):
        next_ping = 0.0
        try:
            while not self._closed.is_set():
                now = time.monotonic()
                if now >= next_ping:
                    self.channel.send({"t": "ping"})
                    next_ping = now + PING_EVERY
                if now - self._last_pong > DEAD_AFTER:
                    self.close("not responding")
                    return
                try:
                    self.channel.send(self._queue.get(timeout=0.5))
                except queue.Empty:
                    pass
        except (OSError, ProtocolError) as e:
            self.close(str(e) or type(e).__name__)

    def _reader(self):
        try:
            while not self._closed.is_set():
                if self.channel.recv().get("t") == "pong":
                    self._last_pong = time.monotonic()
        except (OSError, ProtocolError, ValueError) as e:
            self.close(str(e) or type(e).__name__)


class Server:
    def __init__(self, master_key, port, swap_cmd_ctrl=True, on_event=None):
        self.master_key = master_key
        self.port = port
        self.swap = swap_cmd_ctrl
        self.router = Router(self._on_mode_change)
        self.session = None
        self._lock = threading.Lock()
        self._stopping = threading.Event()
        self._listen_sock = None
        self._capture = None
        # on_event(kind, detail): listening / connected / disconnected / mode / refused
        self._emit = on_event or (lambda kind, detail: None)

    # Called from the OS keyboard hook: must be quick.
    def on_key(self, name, down):
        to_local, to_remote = self.router.key(name, down)
        session = self.session
        if to_remote and session is not None:
            if self.swap and session.peer_os != THIS_OS:
                name = CMD_CTRL_SWAP.get(name, name)
            session.send_key(name, down)
        return to_local

    def run(self):
        """Blocks until stop() is called. Raises CaptureError / OSError on startup problems."""
        self._listen_sock = socket.create_server(("0.0.0.0", self.port))
        try:
            self._capture = start_capture(self.on_key)
        except Exception:
            self._listen_sock.close()
            raise
        address = f"{lan_ip()}:{self.port}"
        log(f"Waiting for the other computer on {address}")
        log("Hotkeys: Ctrl+Alt+1 = this computer, Ctrl+Alt+2 = other computer, "
            "Ctrl+Alt+3 = both  (Ctrl+Option on Mac)")
        self._emit("listening", address)
        try:
            while not self._stopping.is_set():
                try:
                    conn, addr = self._listen_sock.accept()
                except OSError:
                    if self._stopping.is_set():
                        break
                    raise
                threading.Thread(target=self._accept, args=(conn, addr), daemon=True).start()
        finally:
            self.stop()

    def stop(self):
        self._stopping.set()
        if self._capture is not None:
            self._capture.stop()
            self._capture = None
        if self._listen_sock is not None:
            self._listen_sock.close()
        session = self.session
        if session:
            session.close("server stopped")

    def _accept(self, conn, addr):
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.settimeout(5)
        try:
            channel, peer = handshake(conn, self.master_key, True,
                                      {"os": THIS_OS, "name": socket.gethostname()})
        except (OSError, ProtocolError) as e:
            log(f"Rejected connection from {addr[0]}: {e}")
            conn.close()
            return
        conn.settimeout(None)
        if self._stopping.is_set():
            conn.close()
            return
        session = Session(channel, peer, self._on_closed)
        with self._lock:
            old, self.session = self.session, session
        if old:
            old.close("replaced by a new connection")
        self.router.set_connected(True)
        log(f"Connected to {session.peer_name} ({session.peer_os}) at {addr[0]}. "
            "Press Ctrl+Alt+2 to type on it.")
        feedback.connected()
        self._emit("connected", session.peer_name)

    def _on_closed(self, session, reason):
        with self._lock:
            if self.session is not session:
                return
            self.session = None
        self.router.set_connected(False)
        log(f"Disconnected from {session.peer_name}: {reason}")
        self._emit("disconnected", reason)

    def _on_mode_change(self, mode, problem):
        if problem:
            log(f"Can't switch: {problem}")
            feedback.refused()
            self._emit("refused", problem)
            return
        label = {LOCAL: "THIS computer", REMOTE: "the OTHER computer",
                 BOTH: "BOTH computers"}[mode]
        log(f"Keyboard now types on {label}")
        feedback.mode(mode)
        self._emit("mode", mode)
