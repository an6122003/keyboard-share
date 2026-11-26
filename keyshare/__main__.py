"""keyshare: use one keyboard on a Mac and a Windows PC.

    python -m keyshare                     # open the app window
    python -m keyshare server              # on the computer with the keyboard
    python -m keyshare client <server-ip>  # on the other computer
"""

import argparse
import getpass
import os
import sys

from . import feedback
from .capture import CaptureError
from .protocol import DEFAULT_PORT, derive_master_key
from .system import log, mac_check_accessibility


def main(argv=None):
    parser = argparse.ArgumentParser(prog="keyshare", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--quiet", action="store_true", help="no switch sounds")
    sub = parser.add_subparsers(dest="role")
    sub.add_parser("app", help="open the app window (default)")

    s = sub.add_parser("server", help="share this computer's keyboard")
    s.add_argument("--no-swap", action="store_true",
                   help="don't swap Cmd and Ctrl between Mac and Windows")

    c = sub.add_parser("client", help="receive keys from the server")
    c.add_argument("host", help="IP address of the server computer")
    c.add_argument("--dry-run", action="store_true",
                   help="print received keys instead of typing them (for testing)")

    parser.add_argument("--selftest", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.role in (None, "app"):
        from .gui import main as gui_main

        gui_main(selftest=args.selftest)
        return 0
    feedback.enabled = not args.quiet

    secret = os.environ.get("KEYSHARE_SECRET") or getpass.getpass(
        "Shared secret (type the same one on both computers): ")
    if len(secret) < 8:
        log("Warning: a secret of 8+ characters is much safer; your keystrokes are "
            "encrypted with it.")
    master_key = derive_master_key(secret)

    if not (args.role == "client" and args.dry_run) and not mac_check_accessibility():
        log("macOS needs permission first: System Settings > Privacy & Security > "
            "Accessibility" + (" and Input Monitoring" if args.role == "server" else "")
            + ": turn on your Terminal app, then restart keyshare.")
        return 1

    try:
        if args.role == "server":
            from .server import Server

            Server(master_key, args.port, swap_cmd_ctrl=not args.no_swap).run()
        else:
            from .client import run_client
            from .inject import make_injector

            run_client(args.host, args.port, master_key, make_injector(args.dry_run))
    except CaptureError as e:
        log(str(e))
        return 1
    except KeyboardInterrupt:
        log("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
