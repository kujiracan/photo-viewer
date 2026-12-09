# Builds dist\PhotoViewer\PhotoViewer.exe and dist\PhotoViewer-win64.zip
# Usage:  powershell -ExecutionPolicy Bypass -File build.ps1
# Note: not using $ErrorActionPreference = "Stop": in Windows PowerShell 5.1 it
# aborts on any stderr output of native tools (PyInstaller logs INFO to stderr).
# Failures are detected through $LASTEXITCODE instead.
Set-Location $PSScriptRoot

if (-not (Test-Path .venv)) {
    py -3.13 -m venv .venv
}
$py = ".venv\Scripts\python.exe"

& $py -m pip install -q -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

if (-not (Test-Path assets\icon.ico)) {
    & $py tools\make_icon.py
    if ($LASTEXITCODE -ne 0) { throw "icon generation failed" }
}

& $py -m PyInstaller --noconfirm --clean --log-level WARN PhotoViewer.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$zip = "dist\PhotoViewer-win64.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path dist\PhotoViewer -DestinationPath $zip -ErrorAction Stop

$size = "{0:N1} MB" -f ((Get-Item $zip).Length / 1MB)
Write-Host "Built dist\PhotoViewer\PhotoViewer.exe"
Write-Host "Package: $zip ($size)"
