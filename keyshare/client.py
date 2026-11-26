"""Runs on the computer that receives the keystrokes."""

import socket
import threading

from . import feedback
from .protocol import AuthError, ProtocolError, handshake
from .system import THIS_OS, log

DEAD_AFTER = 6.0  # server pings every 2s
RETRY_EVERY = 2.0


class Client:
    def __init__(self, host, port, master_key, injector, on_event=None):
        self.host, self.port = host, port
        self.master_key = master_key
        self.injector = injector
        # on_event(kind, detail): waiting / connected / disconnected / auth_failed
        self._emit = on_event or (lambda kind, detail: None)
        self._stopping = threading.Event()
        self._sock = None

    def stop(self):
        self._stopping.set()
        sock = self._sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def run(self):
        """Connects (and reconnects) until stop() is called."""
        waiting_logged = False
        while not self._stopping.is_set():
            connected = False
            try:
                self._sock = socket.create_connection((self.host, self.port), timeout=5)
                self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                channel, peer = handshake(self._sock, self.master_key, False,
                                          {"os": THIS_OS, "name": socket.gethostname()})
                self._sock.settimeout(DEAD_AFTER)
                connected = True
                name = peer.get("name", self.host)
                log(f"Connected to {name} ({peer.get('os', '?')}). "
                    "Press Ctrl+Alt+2 on that computer to type here.")
                feedback.connected()
                self._emit("connected", name)
                waiting_logged = False
                while True:
                    msg = channel.recv()
                    kind = msg.get("t")
                    if kind == "key":
                        self.injector.key(msg["k"], bool(msg["d"]))
                    elif kind == "ping":
                        channel.send({"t": "pong"})
            except AuthError as e:
                log(f"Connection refused: {e}. Use the same secret on both computers.")
                self._emit("auth_failed", str(e))
                self._stopping.wait(5)
            except (OSError, ProtocolError, ValueError, KeyError) as e:
                if self._stopping.is_set():
                    pass
                elif connected:
                    log(f"Disconnected: {e or type(e).__name__}. Reconnecting...")
                    self._emit("disconnected", str(e) or type(e).__name__)
                elif not waiting_logged:
                    log(f"Waiting for {self.host}:{self.port} (is the server running there?)")
                    self._emit("waiting", f"{self.host}:{self.port}")
                    waiting_logged = True
            finally:
                self.injector.release_all()  # never leave a key stuck down
                if self._sock is not None:
                    self._sock.close()
                    self._sock = None
            self._stopping.wait(RETRY_EVERY)


def run_client(host, port, master_key, injector):
    Client(host, port, master_key, injector).run()
