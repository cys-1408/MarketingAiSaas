@echo off
setlocal
cd /d "%~dp0"
title Marketing Copilot
set "PATH=%USERPROFILE%\.local\bin;%LOCALAPPDATA%\Microsoft\WinGet\Links;%LOCALAPPDATA%\Programs\Ollama;%ProgramFiles%\nodejs;%PATH%"
where uv.exe >nul 2>&1
if errorlevel 1 (
  echo Installing uv with Windows Package Manager...
  winget install --id astral-sh.uv --exact --source winget
  if errorlevel 1 goto failed
)
if not exist ".venv\Scripts\python.exe" (
  uv venv --python 3.12
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" desktop.py %*
if not errorlevel 1 exit /b 0
:failed
echo Setup stopped. Check the message above and retry. Windows App Installer supplies winget.
pause
exit /b 1
