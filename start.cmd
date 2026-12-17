@echo off
setlocal
cd /d "%~dp0"
set "ADB=%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
if not exist "%ADB%" set "ADB=adb"
"%ADB%" reverse tcp:8000 tcp:8000 || goto :fail
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv || goto :fail
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :fail
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log
if errorlevel 1 goto :fail
exit /b 0
:fail
echo Check Python 3.12, Android SDK and the connected device.
pause
exit /b 1
