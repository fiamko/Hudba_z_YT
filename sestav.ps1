# Sestavení nezasahuje do uživatelské hudby. Spouštěj z kořene projektu.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath 'nastroje\node.exe')) { throw 'Chybí nastroje\node.exe.' }
& $python vytvor_ikonu.py
if ($LASTEXITCODE) { throw 'Nepodařilo se vytvořit ikonu.' }
& $python -m PyInstaller --noconfirm Hudba_do_auta.spec
if ($LASTEXITCODE) { throw 'Sestavení selhalo.' }
$cil = Join-Path $PSScriptRoot 'dist\Hudba_do_auta'
Copy-Item -LiteralPath 'nastroje' -Destination $cil -Recurse -Force
Copy-Item -LiteralPath 'README.md','CHANGELOG.md','TRETI_STRANY.md','OVERENI.md' -Destination $cil
& $python priprav_licence.py
if ($LASTEXITCODE) { throw 'Příprava licencí selhala.' }
New-Item -ItemType Directory -Path 'vydani' -Force | Out-Null
Compress-Archive -LiteralPath $cil -DestinationPath 'vydani\Hudba_do_auta-1.0.0-windows-x64.zip' -Force
Get-FileHash -LiteralPath 'vydani\Hudba_do_auta-1.0.0-windows-x64.zip' -Algorithm SHA256 |
    ForEach-Object { "$($_.Hash.ToLower())  Hudba_do_auta-1.0.0-windows-x64.zip" } |
    Set-Content -LiteralPath 'vydani\SHA256SUMS.txt' -Encoding utf8
