@echo off
cd /d "%~dp0"
echo [Nexus] Creating virtual environment...
py -3 -m venv .venv
if errorlevel 1 (
  echo Python 3 was not found. Install Python and enable Add Python to PATH.
  pause
  exit /b 1
)
echo [Nexus] Installing dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo Dependency installation failed.
  pause
  exit /b 1
)
echo Setup complete. Run run.bat.
pause
