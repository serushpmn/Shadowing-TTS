@echo off
setlocal
title EchoSpeak
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Python environment missing. Follow the setup steps in README.md.
    goto failed
)
if not exist "dist\index.html" (
    echo Building EchoSpeak...
    call npm.cmd run build
    if errorlevel 1 goto failed
)
echo Starting EchoSpeak. Keep this window open. Press Ctrl+C to stop.
".venv\Scripts\python.exe" -m backend.launch
if not errorlevel 1 exit /b 0
:failed
echo EchoSpeak could not start. Check the message above.
pause
exit /b 1
