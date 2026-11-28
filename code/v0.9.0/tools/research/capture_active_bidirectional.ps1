param([Parameter(Mandatory=$true)][string]$Godot)
$ErrorActionPreference = 'Stop'
$Project = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Push-Location $Project
try {
    $head = (git rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $head -notmatch '^[0-9a-f]{40}$') { throw 'Cannot determine capture commit' }
    $dirty = @(git status --porcelain --untracked-files=all)
    if ($LASTEXITCODE -ne 0) { throw 'Cannot determine working tree status' }
    if ($dirty.Count -ne 0) { throw 'Commit candidate before capture' }
    $env:SF_CAPTURE_COMMIT = $head
    $env:SF_CAPTURE_WORKTREE = if ($dirty.Count -eq 0) { 'clean' } else { 'dirty_candidate' }
    & $Godot --path $Project --script 'res://tools/research_active_bidirectional.gd'
    if ($LASTEXITCODE -ne 0) { throw 'Bidirectional capture failed; keep incomplete directory.' }
} finally {
    Pop-Location
    Remove-Item Env:SF_CAPTURE_WORKTREE,Env:SF_CAPTURE_COMMIT -ErrorAction SilentlyContinue
}
