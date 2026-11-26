"""The Keyshare app window (Mac and Windows)."""

import json
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from . import feedback, system
from .capture import CaptureError
from .protocol import DEFAULT_PORT, derive_master_key
from .router import BOTH, LOCAL, REMOTE
from .system import THIS_OS, lan_ip, log

MOD = "Ctrl+Option" if THIS_OS == "mac" else "Ctrl+Alt"
COLORS = {"idle": "#6b7280", "wait": "#b45309", "ok": "#15803d",
          LOCAL: "#374151", REMOTE: "#1d4ed8", BOTH: "#7c3aed", "error": "#b91c1c"}


# --- settings ----------------------------------------------------------------

def _config_path():
    if THIS_OS == "mac":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Keyshare", "config.json")


def load_config():
    defaults = {"role": "server", "host": "", "port": DEFAULT_PORT, "swap": True,
                "remember": True, "key": "", "autostart": False, "sounds": True}
    try:
        with open(_config_path(), encoding="utf-8") as f:
            defaults.update(json.load(f))
    except (OSError, ValueError):
        pass
    return defaults


def save_config(cfg):
    path = _config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Only the derived key is stored (never the secret you typed), readable by you only.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


# --- window ------------------------------------------------------------------

class App:
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.events = queue.Queue()
        self.worker = None
        self.thread = None
        self.peer = "the other computer"
        system.log_sink = lambda line: self.events.put(("log", line))

        root.title("Keyshare")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        outer = ttk.Frame(root, padding=14)
        outer.grid(sticky="nsew")

        # Status banner
        self.banner = tk.Frame(outer, bg=COLORS["idle"], padx=12, pady=10)
        self.banner.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        self.status = tk.Label(self.banner, text="Not running", fg="white", bg=COLORS["idle"],
                               font=("TkDefaultFont", 15, "bold"), anchor="w")
        self.status.pack(fill="x")
        self.detail = tk.Label(self.banner, text="Choose a role and press Start.", fg="white",
                               bg=COLORS["idle"], anchor="w", justify="left", wraplength=400)
        self.detail.pack(fill="x")

        # Role
        self.role = tk.StringVar(value=self.cfg["role"])
        ttk.Radiobutton(outer, text="Share this computer's keyboard", value="server",
                        variable=self.role, command=self._refresh_fields).grid(
            row=1, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(outer, text="Receive keys from the other computer", value="client",
                        variable=self.role, command=self._refresh_fields).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(0, 8))

        # Fields
        self.host_label = ttk.Label(outer, text="Other computer's address:")
        self.host_label.grid(row=3, column=0, sticky="w")
        self.host = tk.StringVar(value=self.cfg["host"])
        self.host_entry = ttk.Entry(outer, textvariable=self.host, width=24)
        self.host_entry.grid(row=3, column=1, sticky="ew", pady=2)
        self.my_ip = ttk.Label(outer, text=f"This computer's address: {lan_ip()}")
        self.my_ip.grid(row=4, column=0, columnspan=2, sticky="w", pady=(0, 4))

        ttk.Label(outer, text="Shared secret:").grid(row=5, column=0, sticky="w")
        self.secret = tk.StringVar()
        self.secret_entry = ttk.Entry(outer, textvariable=self.secret, show="•", width=24)
        self.secret_entry.grid(row=5, column=1, sticky="ew", pady=2)
        self.saved_hint = ttk.Label(outer, text="Saved. Leave empty to use it, or type a new one.",
                                    foreground="#6b7280")
        self.saved_hint.grid(row=6, column=0, columnspan=2, sticky="w")

        self.remember = tk.BooleanVar(value=self.cfg["remember"])
        self.swap = tk.BooleanVar(value=self.cfg["swap"])
        self.autostart = tk.BooleanVar(value=self.cfg["autostart"])
        self.sounds = tk.BooleanVar(value=self.cfg["sounds"])
        self.checks = [
            ttk.Checkbutton(outer, text="Remember the secret on this computer", variable=self.remember),
            ttk.Checkbutton(outer, text="Swap Cmd and Ctrl between Mac and Windows", variable=self.swap),
            ttk.Checkbutton(outer, text="Start automatically when Keyshare opens", variable=self.autostart),
            ttk.Checkbutton(outer, text="Play a sound when switching", variable=self.sounds),
        ]
        for i, check in enumerate(self.checks):
            check.grid(row=7 + i, column=0, columnspan=2, sticky="w")

        self.button = ttk.Button(outer, text="Start", command=self.toggle)
        self.button.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(10, 8))

        self.hotkeys = ttk.Label(outer, justify="left", text=(
            f"On the sharing computer's keyboard:\n"
            f"  {MOD}+1   type on this computer\n"
            f"  {MOD}+2   type on the other computer\n"
            f"  {MOD}+3   type on both"))
        self.hotkeys.grid(row=12, column=0, columnspan=2, sticky="w")

        self.log_box = tk.Text(outer, height=7, width=60, state="disabled", wrap="word",
                               font=("TkFixedFont", 10), relief="flat")
        self.log_box.grid(row=13, column=0, columnspan=2, sticky="ew", pady=(10, 0))

        self._refresh_fields()
        root.after(100, self._poll)
        if self.cfg["autostart"] and self.cfg["key"]:
            root.after(400, self.start)

    # --- UI helpers ---

    def _refresh_fields(self):
        running = self.worker is not None
        client = self.role.get() == "client"
        state = "disabled" if running else "normal"
        self.host_entry.configure(state=state if client else "disabled")
        self.host_label.configure(foreground="" if client else "#9ca3af")
        self.secret_entry.configure(state=state)
        for check in self.checks:
            check.configure(state=state)
        if client:
            self.checks[1].configure(state="disabled")  # the swap is decided by the sharing side
        if self.cfg["key"] and not running:
            self.saved_hint.grid()
        else:
            self.saved_hint.grid_remove()
        self.button.configure(text="Stop" if running else "Start")

    def _show(self, title, detail, color):
        self.banner.configure(bg=COLORS[color])
        self.status.configure(text=title, bg=COLORS[color])
        self.detail.configure(text=detail, bg=COLORS[color])

    def _append_log(self, line):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", line + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    # --- start / stop ---

    def toggle(self):
        if self.worker is None:
            self.start()
        else:
            self.stop()

    def start(self):
        if self.worker is not None:
            return
        role = self.role.get()
        host = self.host.get().strip()
        if role == "client" and not host:
            messagebox.showwarning("Keyshare", "Type the other computer's address first.\n"
                                   "It's shown in Keyshare on that computer.")
            return
        secret = self.secret.get()
        if secret:
            if len(secret) < 8:
                log("Tip: a secret of 8+ characters is much safer.")
            key = derive_master_key(secret)
        elif self.cfg["key"]:
            key = bytes.fromhex(self.cfg["key"])
        else:
            messagebox.showwarning("Keyshare", "Type a shared secret.\n"
                                   "Use the same one on both computers.")
            return

        if not system.mac_check_accessibility():
            messagebox.showinfo("Keyshare needs permission", (
                "Open System Settings > Privacy & Security > Accessibility and turn on "
                "Keyshare" + (" (also under Input Monitoring)" if role == "server" else "")
                + ".\n\nThen quit and reopen Keyshare."))
            return

        self.cfg.update(role=role, host=host, swap=self.swap.get(), remember=self.remember.get(),
                        autostart=self.autostart.get(), sounds=self.sounds.get(),
                        key=key.hex() if self.remember.get() else "")
        try:
            save_config(self.cfg)
        except OSError as e:
            log(f"Couldn't save settings: {e}")
        self.secret.set("")
        feedback.enabled = self.sounds.get()

        post = lambda kind, detail: self.events.put((kind, detail))
        if role == "server":
            from .server import Server

            self.worker = Server(key, self.cfg["port"], swap_cmd_ctrl=self.swap.get(), on_event=post)
            self._show("Starting…", "", "wait")
        else:
            from .client import Client
            from .inject import make_injector

            self.worker = Client(host, self.cfg["port"], key, make_injector(), on_event=post)
            self._show(f"Looking for {host}…", "", "wait")
        self.thread = threading.Thread(target=self._run_worker, args=(self.worker,), daemon=True)
        self.thread.start()
        self._refresh_fields()

    def _run_worker(self, worker):
        try:
            worker.run()
        except CaptureError as e:
            self.events.put(("error", str(e)))
        except OSError as e:
            self.events.put(("error", f"Couldn't start: {e}"))
        except Exception as e:  # keep the window alive whatever happens
            self.events.put(("error", f"{type(e).__name__}: {e}"))
        finally:
            self.events.put(("stopped", worker))

    def stop(self):
        worker, thread = self.worker, self.thread
        if worker is None:
            return
        worker.stop()
        if thread is not None:
            thread.join(timeout=3)  # lets the client release any held keys

    def quit(self):
        self.stop()
        self.root.destroy()

    # --- events from the network threads ---

    def _poll(self):
        try:
            while True:
                kind, detail = self.events.get_nowait()
                self._handle(kind, detail)
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _handle(self, kind, detail):
        server = self.role.get() == "server"
        if kind == "log":
            self._append_log(detail)
        elif kind == "listening":
            self._show("Waiting for the other computer",
                       f"On the other computer, open Keyshare, choose \"Receive keys\" "
                       f"and enter: {detail.split(':')[0]}", "wait")
        elif kind == "connected":
            self.peer = detail
            if server:
                self._show(f"Connected to {detail}",
                           f"Press {MOD}+2 to type there, {MOD}+1 to come back.", "ok")
            else:
                self._show(f"Connected to {detail}",
                           f"Press {MOD}+2 on {detail}'s keyboard to type here.", "ok")
        elif kind == "mode":
            title = {LOCAL: "Typing on THIS computer", REMOTE: f"Typing on {self.peer}",
                     BOTH: "Typing on BOTH computers"}[detail]
            self._show(title, f"{MOD}+1 this computer · {MOD}+2 other · {MOD}+3 both", detail)
        elif kind == "refused":
            self.detail.configure(text=f"Can't switch: {detail}.")
        elif kind == "disconnected":
            self._show("Connection lost", "Reconnecting automatically…", "wait")
        elif kind == "waiting":
            self._show(f"Looking for {detail}…",
                       "Make sure Keyshare is running there and set to share its keyboard.", "wait")
        elif kind == "auth_failed":
            self._show("Secret doesn't match", "Type the same secret on both computers.", "error")
        elif kind == "error":
            self._show("Couldn't start", detail, "error")
        elif kind == "stopped" and detail is self.worker:
            self.worker = self.thread = None
            if self.status.cget("text") != "Couldn't start":
                self._show("Not running", "Press Start to begin.", "idle")
            self._refresh_fields()


class _LogWriter:
    """Windowed apps have no console: send stray prints/tracebacks to the log box."""

    def write(self, text):
        for line in text.rstrip().splitlines():
            log(line)

    def flush(self):
        pass


def main(selftest=False):
    if THIS_OS == "windows":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # sharp text on hi-DPI screens
        except Exception:
            pass
    root = tk.Tk()
    app = App(root)
    if sys.stdout is None or getattr(sys, "frozen", False):
        sys.stdout = sys.stderr = _LogWriter()
    if selftest:
        # Used by the build to check everything got bundled.
        from . import client, inject, server  # noqa: F401
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        key = derive_master_key("selftest")
        assert AESGCM(key).decrypt(b"0" * 12, AESGCM(key).encrypt(b"0" * 12, b"ok", None), None) == b"ok"
        if THIS_OS == "mac":
            import AppKit, HIServices, Quartz  # noqa: F401,E401
        elif THIS_OS == "windows":
            import pynput.keyboard._win32  # noqa: F401
        root.after(800, root.destroy)
    root.mainloop()
    if selftest:
        sys.__stdout__ and print("selftest ok", file=sys.__stdout__, flush=True)
    return app
