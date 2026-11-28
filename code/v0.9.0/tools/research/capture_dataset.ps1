param(
    [Parameter(Mandatory=$true)][string]$Godot,
    [Parameter(Mandatory=$true)][ValidateSet('smoke','formal')][string]$Profile
)
$ErrorActionPreference = 'Stop'
$Project = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Push-Location $Project
try {
    $dirty = @(git status --porcelain --untracked-files=all)
    if ($LASTEXITCODE -ne 0 -or $dirty.Count -ne 0) { throw 'Commit the candidate and all imported UID files first; do not add raw datasets.' }
    $head = (git rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $head -notmatch '^[0-9a-f]{40}$') { throw 'Cannot determine capture commit' }
    $env:SF_BASELINE_COMMIT = '4b9c40b'
    $env:SF_CAPTURE_COMMIT = $head
    $env:SF_CAPTURE_WORKTREE = 'clean'
    $env:SF_DATASET_PROFILE = $Profile
    & $Godot --path $Project --script 'res://tools/research_dataset_capture.gd'
    if ($LASTEXITCODE -ne 0) { throw 'Dataset capture failed; keep incomplete directory for debugging.' }
} finally {
    Pop-Location
    Remove-Item Env:SF_DATASET_PROFILE,Env:SF_CAPTURE_WORKTREE,Env:SF_CAPTURE_COMMIT -ErrorAction SilentlyContinue
}
