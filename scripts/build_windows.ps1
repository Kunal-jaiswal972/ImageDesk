param([switch]$OneFile)

$ErrorActionPreference = "Stop"

if ($env:OS -ne "Windows_NT") {
    throw "Build the Windows package on Windows; PyInstaller does not cross-compile."
}

$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $projectRoot
try {
    python -m pip install -r requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw "Could not install build dependencies." }

    New-Item -ItemType Directory -Force build | Out-Null
    if ($OneFile) {
        $previousOneFile = $env:IMAGEDESK_ONEFILE
        try {
            $env:IMAGEDESK_ONEFILE = "1"
            New-Item -ItemType Directory -Force dist\check | Out-Null
            python -m PyInstaller --noconfirm --clean --distpath dist\check --workpath build\onefile packaging\ImageDesk.spec
            if ($LASTEXITCODE -ne 0) { throw "PyInstaller one-file build failed." }
        }
        finally {
            if ($null -eq $previousOneFile) {
                Remove-Item Env:\IMAGEDESK_ONEFILE -ErrorAction SilentlyContinue
            }
            else {
                $env:IMAGEDESK_ONEFILE = $previousOneFile
            }
        }
        Write-Host "Check build complete: dist\check\ImageDesk.exe"
        return
    }

    python -m PyInstaller --noconfirm --clean packaging\ImageDesk.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

    $isccCommand = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    $isccPath = if ($isccCommand) { $isccCommand.Source } else { $null }
    if (-not $isccPath) {
        $candidates = @(
            (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
            (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
        )
        foreach ($candidate in $candidates) {
            if (Test-Path -LiteralPath $candidate) { $isccPath = $candidate; break }
        }
    }
    if (-not $isccPath) {
        throw "Inno Setup 6 was not found. Install it from https://jrsoftware.org/isinfo.php and rerun this script."
    }

    $version = python -c "from imagedesk import __version__; print(__version__)"
    if ($LASTEXITCODE -ne 0) { throw "Could not read the ImageDesk version." }
    New-Item -ItemType Directory -Force dist\release | Out-Null
    & $isccPath "/DAppVersion=$version" "/O$projectRoot\dist\release" packaging\windows\installer.iss
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed." }

    $installerPath = Join-Path $projectRoot "dist\release\ImageDesk-Setup.exe"
    if (-not (Test-Path -LiteralPath $installerPath -PathType Leaf)) {
        throw "Inno Setup completed without producing the expected installer."
    }
    $bundlePath = Join-Path $projectRoot "dist\ImageDesk"
    if (Test-Path -LiteralPath $bundlePath -PathType Container) {
        Remove-Item -LiteralPath $bundlePath -Recurse -Force
    }

    Write-Host "Build complete: dist\release\ImageDesk-Setup.exe"
}
finally {
    Pop-Location
}
