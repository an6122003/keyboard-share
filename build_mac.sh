#!/bin/sh
# Builds dist/Keyshare.app on macOS.
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt pyinstaller
.venv/bin/pyinstaller --noconfirm --log-level WARN keyshare.spec
dist/Keyshare.app/Contents/MacOS/Keyshare --selftest
echo "Done: dist/Keyshare.app"
