@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Run run.bat first to create the virtual environment.
    pause
    exit /b 1
)

echo Installing PyInstaller...
".venv\Scripts\python.exe" -m pip install pyinstaller

echo Building standalone ScreenAssistant.exe...
".venv\Scripts\pyinstaller.exe" --noconsole --onefile --name ScreenAssistant main.py

echo.
echo Done! Executable is at: dist\ScreenAssistant.exe
pause
