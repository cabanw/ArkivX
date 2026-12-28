# Builds dist\ArkivX-<version>_x64.msix to upload to the Microsoft Store.
#
# Usage, from the repository root:
#   powershell -ExecutionPolicy Bypass -File packaging\build_msix.ps1 -Version 1.0.0.0
#
# What it does:
#   1. Runs the tests (stops if they fail).
#   2. Builds with PyInstaller in folder mode (--onedir) with the high-DPI manifest, the recommended
#      mode inside an MSIX: it starts faster than --onefile and does not
#      extract to %TEMP%. Includes sv-ttk (Windows 11 theme).
#   3. Assembles build\msix\stage with the manifest, icons and the app.
#   4. Packs it with makeappx.exe (Windows SDK) -> dist\ArkivX-<version>_x64.msix
#
# The .msix is NOT signed here: the Microsoft Store signs it for free during
# certification.
# To try it on your PC before uploading (requires Developer Mode):
#   Add-AppxPackage -Register build\msix\stage\AppxManifest.xml
# and to remove it:
#   Get-AppxPackage WCDeveloper-US.ArkivX | Remove-AppxPackage
#
# Requirements: Python 3.11+ and the Windows SDK (includes makeappx.exe).
#   winget install Microsoft.WindowsSDK.10.0.26100
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^\d+\.\d+\.\d+\.0$')]   # the Store requires the last number to be 0
    [string]$Version,
    [string]$Python = "python"
)
$ErrorActionPreference = "Continue"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$build = Join-Path $root "build"
$venv = Join-Path $build "venv-msix"
$py = Join-Path $venv "Scripts\python.exe"
$msixSrc = Join-Path $PSScriptRoot "msix"
$stage = Join-Path $build "msix\stage"
$dist = Join-Path $root "dist"

# --- 0. makeappx.exe from the Windows SDK
$makeappx = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\makeappx.exe" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1
if (-not $makeappx) {
    throw "makeappx.exe not found. Install the Windows SDK: winget install Microsoft.WindowsSDK.10.0.26100"
}

# --- 1. Tests
Write-Host "== Tests"
& $Python -m unittest discover -s tests -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed: the MSIX will not be built." }

# --- 2. Clean environment + PyInstaller (--onedir)
if (-not (Test-Path $py)) {
    Write-Host "== Creating virtual environment in build\venv-msix"
    & $Python -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create the virtual environment." }
}
Write-Host "== Installing PyInstaller and sv-ttk"
& $py -m pip install --quiet --disable-pip-version-check pyinstaller "sv-ttk>=2.6"
if ($LASTEXITCODE -ne 0) { throw "Could not install PyInstaller / sv-ttk." }
# Without send2trash, removed duplicates go to the quarantine and Undo can
# restore them (same default as build_exe.ps1).
& $py -m pip show --quiet send2trash *> $null
if ($LASTEXITCODE -eq 0) { & $py -m pip uninstall --quiet --yes send2trash }

Write-Host "== Building (onedir)"
$pyiDist = Join-Path $build "msix\pyi-dist"
& $py -m PyInstaller --noconfirm --clean --onedir --windowed --name ArkivX `
    --icon (Join-Path $msixSrc "ArkivX.ico") `
    --manifest (Join-Path $msixSrc "dpi.manifest") `
    --collect-data sv_ttk `
    --paths $root `
    --distpath $pyiDist `
    --workpath (Join-Path $build "msix\work") `
    --specpath (Join-Path $build "msix") `
    (Join-Path $PSScriptRoot "ArkivX.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

# --- 3. Staging folder
Write-Host "== Assembling build\msix\stage"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage | Out-Null
Copy-Item (Join-Path $pyiDist "ArkivX") (Join-Path $stage "ArkivX") -Recurse
Copy-Item (Join-Path $msixSrc "Assets") (Join-Path $stage "Assets") -Recurse
$manifest = Get-Content (Join-Path $msixSrc "AppxManifest.xml") -Raw -Encoding UTF8
$manifest = $manifest.Replace("__VERSION__", $Version)
[IO.File]::WriteAllText((Join-Path $stage "AppxManifest.xml"), $manifest, (New-Object Text.UTF8Encoding $false))

# --- 4. Pack
New-Item -ItemType Directory -Path $dist -Force | Out-Null
$output = Join-Path $dist "ArkivX-$($Version)_x64.msix"
if (Test-Path $output) { Remove-Item $output -Force }
Write-Host "== makeappx pack"
& $makeappx.FullName pack /d $stage /p $output /o
if ($LASTEXITCODE -ne 0) { throw "makeappx failed." }

$mb = [math]::Round((Get-Item $output).Length / 1MB, 1)
Write-Host "== Done: $output ($mb MB)"
Write-Host "   Upload it in Partner Center > ArkivX > Start submission > Packages."
