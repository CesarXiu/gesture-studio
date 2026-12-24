# Build the Gesture Studio installer:  .\tools\build_release.ps1
# 1) PyInstaller -> dist\GestureStudio\   2) Inno Setup -> dist\GestureStudio-<version>-setup.exe
# Needs: .\.venv with requirements.txt + requirements-build.txt, and Inno Setup 6
# (winget install JRSoftware.InnoSetup).
# native tools log to stderr (an error for Windows PowerShell with "Stop"): check exit codes instead
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"

$version = (& $py -c "import sys; sys.path.insert(0, 'src'); import gesture_studio; print(gesture_studio.__version__)").Trim()
Write-Host "Gesture Studio $version"

& $py -m PyInstaller packaging\gesture_studio.spec --noconfirm --clean --workpath build --distpath dist
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falló" }

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "No se encontró Inno Setup 6 (winget install JRSoftware.InnoSetup)" }
& $iscc "/DAppVersion=$version" packaging\installer.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup falló" }

$setup = Join-Path $root "dist\GestureStudio-$version-setup.exe"
$hash = (Get-FileHash $setup -Algorithm SHA256).Hash.ToLower()
Write-Host "Listo: $setup"
Write-Host "SHA-256: $hash"
