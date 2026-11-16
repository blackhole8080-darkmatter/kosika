# Builds Kosika Studio into a folder a person can copy anywhere and run.
#
#     powershell -ExecutionPolicy Bypass -File packaging\build.ps1
#
# The result is dist\Kosika Studio\Kosika Studio.exe. Check it without
# touching it:
#
#     "dist\Kosika Studio\Kosika Studio.exe" --self-test 8
#
# which opens the window, looks at what the page drew, closes, and writes what
# it saw to %LOCALAPPDATA%\kosika\studio.log.

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here
Set-Location $root

# The window's icon, drawn by the same code the shortcut uses.
python -c "import shutil; from kosika.desktop_app import write_icon; shutil.copyfile(write_icon(), 'packaging/kosika.ico')"

python -m PyInstaller packaging/kosika_studio.spec --noconfirm
if ($LASTEXITCODE -ne 0) { throw "PyInstaller did not finish" }

Write-Output ""
Write-Output "Built: dist\Kosika Studio\Kosika Studio.exe"
