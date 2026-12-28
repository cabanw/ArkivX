# MSIX packaging for the Microsoft Store

| File | Purpose |
|---|---|
| `AppxManifest.xml` | App identity (from Partner Center → ArkivX → Product identity). Do not change Name/Publisher. Language: `en-US`. |
| `Assets/*.png` | Store and Start menu icons (placeholder "AX" icons; replace them with the final design, same names and sizes). |
| `ArkivX.ico` | Icon of the executable. |
| `../build_msix.ps1` | Tests → PyInstaller (onedir, with sv-ttk) → `makeappx` → `dist\ArkivX-<version>_x64.msix`. |

## Steps

1. Install the Windows SDK once: `winget install Microsoft.WindowsSDK.10.0.26100`
2. From the repository root:
   `powershell -ExecutionPolicy Bypass -File packaging\build_msix.ps1 -Version 1.0.0.0`
3. Try it locally (Developer Mode on):
   `Add-AppxPackage -Register build\msix\stage\AppxManifest.xml` → open ArkivX from Start.
   Remove it: `Get-AppxPackage WCDeveloper-US.ArkivX | Remove-AppxPackage`
4. Optional: run the Windows App Certification Kit (`appcert.exe`, included in the SDK) on the package.
5. Upload `dist\ArkivX-1.0.0.0_x64.msix` in Partner Center → ArkivX → Start submission → Packages.
   The Store signs the package; no certificate of your own is needed.

Every new submission needs a higher version (1.0.1.0, 1.1.0.0…); the last number is always 0.
User data stays in `%USERPROFILE%\.arkivx\` (outside AppData, so it is not virtualized by MSIX).

## Submission notes for certification

`runFullTrust` justification: *ArkivX is a Win32 desktop app (Python/Tkinter
packaged with PyInstaller) that organizes and de-duplicates local files in
folders the user selects. It needs full trust to read and move those files.*
