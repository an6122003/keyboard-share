# PyInstaller build file. Build on each system with:  pyinstaller keyshare.spec
# macOS -> dist/Keyshare.app     Windows -> dist/Keyshare.exe
import sys

mac = sys.platform == "darwin"

a = Analysis(
    ["keyshare_app.py"],
    hiddenimports=[] if mac else ["pynput.keyboard._win32", "pynput.mouse._win32"],
    excludes=["pynput", "pytest"] if mac else ["pytest"],
)
pyz = PYZ(a.pure)

if mac:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Keyshare", console=False)
    coll = COLLECT(exe, a.binaries, a.datas, name="Keyshare")
    app = BUNDLE(
        coll,
        name="Keyshare.app",
        bundle_identifier="local.keyshare.app",
        info_plist={
            "CFBundleShortVersionString": "1.0",
            "NSHighResolutionCapable": True,
            "NSLocalNetworkUsageDescription":
                "Keyshare connects to your other computer on the local network to share your keyboard.",
        },
    )
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="Keyshare", console=False)
