# Makes dist\TRSDrive-Setup.exe. Needs Python 3.8 or later and Inno Setup 6.
#   powershell -ExecutionPolicy Bypass -File windows\build.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
function Check { if ($LASTEXITCODE) { throw "That failed." } }

python -m pip install --quiet -r windows\requirements.txt; Check
New-Item -ItemType Directory -Force build | Out-Null
python windows\icon.py build\TRSDrive.ico; Check
$top = (Get-Location).Path
python -m PyInstaller --noconfirm --clean --windowed --name TRSDrive --icon "$top\build\TRSDrive.ico" `
    --paths . --paths windows --add-data "$top\trs80;trs80" --specpath build `
    --hidden-import pystray._win32 --hidden-import PIL._tkinter_finder windows\app.py; Check
$version = python -c "import trsdrive; print(trsdrive.VERSION)"; Check
$inno = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $inno) { throw "Install Inno Setup 6 first: https://jrsoftware.org/isdl.php" }
& $inno /Qp "/DVersion=$version" windows\installer.iss; Check
Get-Item dist\TRSDrive-Setup.exe
