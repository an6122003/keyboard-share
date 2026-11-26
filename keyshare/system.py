import socket
import sys
import time

THIS_OS = {"darwin": "mac", "win32": "windows"}.get(sys.platform, sys.platform)


log_sink = None  # the app window sets this to show the log


def log(message):
    line = f"[{time.strftime('%H:%M:%S')}] {message}"
    if log_sink is not None:
        log_sink(line)
    else:
        print(line, flush=True)


def lan_ip():
    """Best guess at this computer's local network address (sends no packets)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return socket.gethostbyname(socket.gethostname())
    finally:
        s.close()


def mac_check_accessibility():
    """On macOS, ask for the Accessibility permission if we don't have it yet."""
    if sys.platform != "darwin":
        return True
    try:
        import HIServices

        return bool(HIServices.AXIsProcessTrustedWithOptions(
            {HIServices.kAXTrustedCheckOptionPrompt: True}))
    except Exception:
        return True
