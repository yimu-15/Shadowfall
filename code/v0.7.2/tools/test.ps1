param([Parameter(Mandatory=$true)][string]$Godot)
$ErrorActionPreference = 'Stop'
$Project = Split-Path -Parent $PSScriptRoot
if (!(Test-Path -LiteralPath $Godot)) { throw "Godot executable not found: $Godot" }
& $Godot --headless --path $Project --editor --import
if ($LASTEXITCODE -ne 0) { throw 'Godot project import failed.' }
$Logs = Join-Path $Project 'build\logs'
New-Item -ItemType Directory -Path $Logs -Force | Out-Null
$Tests = [ordered]@{
    smoke = 62
    skills_smoke = 42
    inventory_smoke = 54
    localization_smoke = 12
    shop_smoke = 45
    navigation_smoke = 42
    progression_smoke = 47
    adventure_smoke = 51
    exploration_smoke = 47
    dungeon_smoke = 62
    quest_smoke = 64
    arsenal_smoke = 64
    presentation_smoke = 37
    boss_smoke = 68
    ending_smoke = 60
    save_smoke = 80
    release_smoke = 48
}
foreach ($Test in $Tests.Keys) {
    Write-Host "===== RUNNING $Test =====" -ForegroundColor Cyan
    $Log = Join-Path $Logs "SF-P3-004_$Test.log"
    & $Godot --headless --path $Project --script "res://tests/$Test.gd" 2>&1 | Tee-Object -FilePath $Log
    $ExitCode = $LASTEXITCODE
    Write-Host "Godot exit code: $ExitCode"
    if ($ExitCode -ne 0) { throw "Test failed: $Test" }
    $Expected = $Tests[$Test]
    if (-not (Select-String -Path $Log -Pattern "SHADOWFALL_\w+: PASS failures=0 checks=$Expected$" -Quiet)) { throw "Expected PASS summary missing: $Test" }
    if (Select-String -Path $Log -Pattern 'SCRIPT ERROR|Parse Error|ERROR:' -Quiet) { throw "Godot error detected: $Test" }
}
Write-Host 'SF-P3-004 all suites passed.' -ForegroundColor Green
