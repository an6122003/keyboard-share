@echo off
rem Builds dist\Keyshare.exe on Windows.
rem Needs Python 3.9+ from python.org, only for building (the .exe runs without it).
cd /d "%~dp0"
py -m venv .venv || goto :error
.venv\Scripts\python -m pip install -r requirements.txt pyinstaller || goto :error
.venv\Scripts\pyinstaller --noconfirm keyshare.spec || goto :error
start /wait "" dist\Keyshare.exe --selftest || goto :error
echo.
echo Done: dist\Keyshare.exe
exit /b 0
:error
echo Build failed.
exit /b 1
