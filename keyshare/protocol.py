"""Encrypted connection between the two computers.

Keystrokes include passwords, so nothing goes over the network in the clear:

* Both sides know a shared secret. A master key is derived from it once.
* On connect, each side sends a random 16-byte nonce. The session key is
  HMAC(master_key, client_nonce + server_nonce), so every connection gets a
  fresh key and old traffic can't be replayed into a new one.
* Every message is AES-GCM encrypted. The nonce is a per-direction counter, so
  messages that are replayed, reordered, reflected back or tampered with fail.
* A peer with the wrong secret fails on the very first message.
"""

import hashlib
import hmac
import json
import os
import struct
import threading

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

DEFAULT_PORT = 24810
MAGIC = b"KSH1"
MAX_FRAME = 4096


class ProtocolError(Exception):
    """The other side isn't speaking our protocol."""


class AuthError(ProtocolError):
    """The other side used a different secret (or the data was tampered with)."""


def derive_master_key(secret):
    return hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), b"keyshare/v1", 200_000)


def _recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("connection closed")
        buf += chunk
    return bytes(buf)


class Channel:
    """Ordered, encrypted, authenticated JSON messages over a TCP socket."""

    def __init__(self, sock, session_key, is_server):
        self.sock = sock
        self._aead = AESGCM(session_key)
        self._send_prefix = b"srv>" if is_server else b"cli>"
        self._recv_prefix = b"cli>" if is_server else b"srv>"
        self._send_counter = 0
        self._recv_counter = 0
        self._send_lock = threading.Lock()

    def send(self, msg):
        data = json.dumps(msg, separators=(",", ":")).encode("utf-8")
        with self._send_lock:
            nonce = self._send_prefix + self._send_counter.to_bytes(8, "big")
            self._send_counter += 1
            frame = self._aead.encrypt(nonce, data, None)
            self.sock.sendall(struct.pack(">H", len(frame)) + frame)

    def recv(self):
        (length,) = struct.unpack(">H", _recv_exact(self.sock, 2))
        if length > MAX_FRAME:
            raise ProtocolError("frame too large")
        frame = _recv_exact(self.sock, length)
        nonce = self._recv_prefix + self._recv_counter.to_bytes(8, "big")
        self._recv_counter += 1
        try:
            data = self._aead.decrypt(nonce, frame, None)
        except InvalidTag:
            raise AuthError("secret doesn't match the other computer") from None
        return json.loads(data)


def handshake(sock, master_key, is_server, my_info):
    """Set up an encrypted channel. Returns (channel, peer_info dict)."""
    my_nonce = os.urandom(16)
    sock.sendall(MAGIC + my_nonce)
    header = _recv_exact(sock, len(MAGIC) + 16)
    if header[: len(MAGIC)] != MAGIC:
        raise ProtocolError("the other side is not keyshare")
    peer_nonce = header[len(MAGIC):]

    client_nonce, server_nonce = (peer_nonce, my_nonce) if is_server else (my_nonce, peer_nonce)
    session_key = hmac.new(
        master_key, b"session" + client_nonce + server_nonce, hashlib.sha256
    ).digest()

    channel = Channel(sock, session_key, is_server)
    channel.send({"t": "hello", **my_info})
    peer = channel.recv()
    if peer.get("t") != "hello":
        raise ProtocolError("unexpected first message")
    return channel, peer
