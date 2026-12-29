# WSJT-X DX Expedition als Windows-App bauen:
#   packaging\dist\WSJT-X DX Expedition\WSJT-X DX Expedition.exe  (Ordner, ohne Installation lauffähig)
#   packaging\dist\WSJT-X-DX-Expedition-<Version>-Windows-x64.zip  (zum Weitergeben)
#
# Voraussetzung: Python 3 (64 Bit) von python.org.
# Aufruf (PowerShell):  powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
# Der Decoder (decoder\*.exe) wird so genommen, wie er im Repository liegt.
$ErrorActionPreference = "Stop"
$Hier   = Split-Path -Parent $MyInvocation.MyCommand.Path
$Wurzel = Split-Path -Parent $Hier
$Bau    = Join-Path $Hier "build"
$Dist   = Join-Path $Hier "dist"
$Name   = "WSJT-X DX Expedition"
$Version = (Select-String -Path (Join-Path $Wurzel "version.py") -Pattern '^VERSION = "(.*)"').Matches[0].Groups[1].Value
"== WSJT-X DX Expedition $Version für Windows"

New-Item -ItemType Directory -Force $Bau | Out-Null
$Venv = Join-Path $Bau "venv"
if (-not (Test-Path "$Venv\Scripts\python.exe")) {
    $py = (Get-Command py -ErrorAction SilentlyContinue)
    if ($py) { & py -3 -m venv $Venv } else { & python -m venv $Venv }
}
$Python = "$Venv\Scripts\python.exe"
& $Python -m pip install -q --upgrade pip
& $Python -m pip install -q PyQt5 numpy pyinstaller
if ($LASTEXITCODE -ne 0) { throw "pip install ist fehlgeschlagen" }

$Ziel = Join-Path $Dist $Name
if (Test-Path $Ziel) { Remove-Item -Recurse -Force $Ziel }
& $Python -m PyInstaller --noconfirm --clean --log-level WARN --distpath $Dist --workpath (Join-Path $Bau "pyinstaller") `
    (Join-Path $Hier "WSJT-X-DX-Expedition.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller ist fehlgeschlagen" }

$Zip = Join-Path $Dist "WSJT-X-DX-Expedition-$Version-Windows-x64.zip"
if (Test-Path $Zip) { Remove-Item -Force $Zip }
# tar (in Windows 10/11 enthalten) schreibt ein normales Zip; Compress-Archive aus PowerShell 5 nähme „\“ in den Pfaden
& tar.exe -a -c -f $Zip -C $Dist $Name
if ($LASTEXITCODE -ne 0) { throw "Zip ist fehlgeschlagen" }
"== fertig: $Ziel\$Name.exe"
"==         $Zip"
