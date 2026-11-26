"""Entry point for the packaged Keyshare app."""
import sys

from keyshare.__main__ import main

sys.exit(main(sys.argv[1:] or ["app"]))
