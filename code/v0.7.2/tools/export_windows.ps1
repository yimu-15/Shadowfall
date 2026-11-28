param([Parameter(Mandatory=$true)][string]$Godot)
$ErrorActionPreference = 'Stop'
$Project = Split-Path -Parent $PSScriptRoot
if (!(Test-Path -LiteralPath $Godot)) { throw "Godot executable not found: $Godot" }
$Output = Join-Path $Project 'exports\windows'
$Stage = Join-Path $Project 'exports\windows_stage'
$Archive = Join-Path $Project 'exports\Shadowfall_v0.3.0_Windows_x64.zip'
# Stage new output separately so a failed export cannot be mistaken for a fresh release.
if (Test-Path -LiteralPath $Stage) { Remove-Item -LiteralPath $Stage -Recurse -Force }
New-Item -ItemType Directory -Path $Stage -Force | Out-Null
& $Godot --headless --path $Project --editor --import
if ($LASTEXITCODE -ne 0) { throw 'Godot import failed.' }
$Exe = Join-Path $Stage 'Shadowfall.exe'
$Pck = Join-Path $Stage 'Shadowfall.pck'
& $Godot --headless --path $Project --export-release 'Windows Desktop' $Exe
if ($LASTEXITCODE -ne 0) { throw 'Export failed. Install matching Godot export templates in the editor.' }
foreach ($File in @($Exe,$Pck)) {
    if (!(Test-Path -LiteralPath $File) -or (Get-Item -LiteralPath $File).Length -le 0) { throw "Missing export file: $File" }
}
# Keep both files together. No engine installation is required for the exported game.
Copy-Item -LiteralPath (Join-Path $Project 'docs\PLAYER_GUIDE.md') -Destination $Stage
if (Test-Path -LiteralPath $Output) { Remove-Item -LiteralPath $Output -Recurse -Force }
Move-Item -LiteralPath $Stage -Destination $Output
if (Test-Path -LiteralPath $Archive) { Remove-Item -LiteralPath $Archive -Force }
Compress-Archive -Path (Join-Path $Output '*') -DestinationPath $Archive
Get-FileHash -Algorithm SHA256 -LiteralPath $Archive
Write-Host "Export files created: $Output" -ForegroundColor Green
Write-Host 'Launch Shadowfall.exe and perform GUI smoke checks before tagging the release.'
