# Keyshare

Use one keyboard on both your Mac and your Windows PC over the local network.
Switch with a hotkey to type on this computer, the other one, or both at once.

## Quick start (apps)

1. **Mac**: open `dist/Keyshare.app` (move it to Applications first if you like).
   **Windows**: run `Keyshare.exe` (see *Building* below to get it).
2. On the computer whose keyboard you'll type on, choose **Share this computer's
   keyboard**, type a shared secret, and press **Start**. It shows this computer's
   address, e.g. `192.168.1.20`.
3. On the other computer, choose **Receive keys from the other computer**, enter
   that address and the same secret, and press **Start**.
4. When both say *Connected*, press `Ctrl+Option+2` (Mac) / `Ctrl+Alt+2` (Windows)
   on the sharing keyboard and type.

Tick **Remember the secret** and **Start automatically** so next time you just
open the app. Only a key derived from the secret is saved, never the secret itself.

## Hotkeys (on the sharing computer's keyboard)

| Keys | Typing goes to |
|---|---|
| `Ctrl+Alt+1` (Mac: `Ctrl+Option+1`) | this computer |
| `Ctrl+Alt+2` | the other computer |
| `Ctrl+Alt+3` | both computers |

The coloured bar in the app shows where you're typing, and you hear a short
sound on each switch. If the connection drops, the keyboard goes back to the
sharing computer automatically.

When the two computers run different systems, **Cmd and Ctrl are swapped**, so
`Cmd+C` on the Mac becomes `Ctrl+C` on Windows and vice versa (untick the option
to turn this off).

## First-run prompts

- **Mac**: allow Keyshare in **System Settings > Privacy & Security >
  Accessibility** (and **Input Monitoring** on the sharing Mac), then quit and
  reopen it. Allow "find devices on your local network" if asked.
  Rebuilding the app can make macOS ask again.
- **Windows**: SmartScreen may say "Windows protected your PC" because the app
  isn't signed: click **More info > Run anyway**. Allow Windows Firewall access
  on private networks if Windows is the sharing computer.
- To type into Windows apps running as administrator, run Keyshare as administrator.

## Building

The apps are built with PyInstaller. Each system must build its own app.

- **Mac**: `./build_mac.sh` → `dist/Keyshare.app`
- **Windows** (needs Python from python.org, only to build): double-click
  `build_windows.bat` → `dist\Keyshare.exe`
- **Without Python on Windows**: push this folder to a GitHub repository. The
  workflow in `.github/workflows/build.yml` builds both apps and attaches them to
  the run (Actions tab > latest run > Artifacts).

## Command line (optional)

```bash
python -m keyshare server              # share this keyboard
python -m keyshare client 192.168.1.20 # receive keys
python -m keyshare client 192.168.1.20 --dry-run   # print keys instead of typing
```
Set `KEYSHARE_SECRET` to skip the secret prompt.

## Security

All traffic is encrypted (AES-GCM, with a key derived from your secret), and a
computer with the wrong secret is rejected. Use a secret that isn't easy to guess.

## Limitations

- Keyboard only (no mouse or clipboard sharing).
- `Ctrl+Alt+Del` can't be sent to Windows (Windows blocks this for all apps).
- macOS ignores keys while "Secure Keyboard Entry" or a password field is active
  on the sharing Mac.
- Caps Lock and the Mac `fn` key are not sent to a Mac.
- Media/brightness keys on a MacBook's top row stay on the Mac.

## Tests

```bash
.venv/bin/python -m pytest tests
```
