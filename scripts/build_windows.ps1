$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $projectRoot
try {
    python -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "Could not upgrade pip." }

    python -m pip install -r requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw "Could not install build dependencies." }

    python -m PyInstaller --noconfirm --clean packaging\ImageDesk.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

    Write-Host "Build complete: dist\ImageDesk\ImageDesk.exe"
}
finally {
    Pop-Location
}
