@echo off
setlocal
cd /d "%~dp0"
py -3.12 tools\sign_windows.py --check
if errorlevel 1 (
  echo Signing preflight failed. Review the error above.
  pause
  exit /b 1
)
echo Signing tools and account configuration are ready.
pause
