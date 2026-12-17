$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
if (!(Test-Path $adb)) { $adb = (Get-Command adb).Source }
& $adb reverse tcp:8000 tcp:8000
if ($LASTEXITCODE) { throw "Connect one authorized Android device or start one emulator." }
$python = ".\.venv\Scripts\python.exe"
if (!(Test-Path $python)) {
    py -3.12 -m venv .venv
    if ($LASTEXITCODE) { throw "Python 3.12 required." }
}
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw "Dependency installation failed." }
& $python -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log
