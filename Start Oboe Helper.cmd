@echo off
setlocal
cd /d "%~dp0"
if exist ".venv-helper\Scripts\python.exe" (
  ".venv-helper\Scripts\python.exe" -u helper\windows_launcher.py %*
) else (
  py -3 -u helper\windows_launcher.py %*
)
if errorlevel 1 (
  echo Helper launch failed. The details are above. Python 3.10 or later is required.
  pause
)
