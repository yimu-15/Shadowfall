param([Parameter(Mandatory=$true)][string]$Godot)
$ErrorActionPreference = 'Stop'
$Project = Split-Path -Parent $PSScriptRoot
if (!(Test-Path -LiteralPath $Godot)) { throw "Godot executable not found: $Godot" }
& $Godot --path $Project
exit $LASTEXITCODE
