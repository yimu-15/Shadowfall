param([Parameter(Mandatory=$true)][string]$Godot, [Parameter(Mandatory=$true)][ValidateSet("holdout_smoke","holdout")][string]$Split)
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
    $env:SF_CF_SPLIT = $Split
    python .\tools\research\frozen_relational.py check
    if ($LASTEXITCODE -ne 0) { throw "Frozen model check failed" }
    $env:SF_FREEZE_SHA = (Get-FileHash -Algorithm SHA256 -LiteralPath ".\data\research\frozen_v066\bundle.json").Hash.ToLowerInvariant()
    if ($Split -eq "holdout") {
        python .\tools\research\frozen_relational.py check-smoke
        if ($LASTEXITCODE -ne 0) { throw "Holdout smoke audit required" }
    }
    # A GDScript runtime error can terminate without a nonzero process exit code.
    # Only a new, complete run from this invocation can satisfy the wrapper.
    $ResearchRoot = Join-Path $Project 'data\research'
    $Pattern = "counterfactual_${Split}_*"
    $Before = @()
    if (Test-Path -LiteralPath $ResearchRoot -PathType Container) {
        $Before = @(Get-ChildItem -LiteralPath $ResearchRoot -Directory -Filter $Pattern | ForEach-Object { $_.Name })
    }
    foreach ($Name in $Before) {
        if (Test-Path -LiteralPath (Join-Path (Join-Path $ResearchRoot $Name) "COMPLETE")) { throw "A complete capture already exists for this split; no selective recapture." }
    }
    & $Godot --path $Project --script 'res://tools/research_counterfactual_holdout.gd'
    $CaptureExit = $LASTEXITCODE
    if ($CaptureExit -ne 0) { throw 'Counterfactual capture failed; keep incomplete directory.' }
    if (-not (Test-Path -LiteralPath $ResearchRoot -PathType Container)) { throw 'No capture directory created.' }
    $NewRuns = @(Get-ChildItem -LiteralPath $ResearchRoot -Directory -Filter $Pattern | Where-Object { $Before -notcontains $_.Name })
    if ($NewRuns.Count -ne 1) { throw 'Expected exactly one new capture directory; preserve all runs for diagnosis.' }
    $Marker = Join-Path $NewRuns[0].FullName 'COMPLETE'
    if (-not (Test-Path -LiteralPath $Marker -PathType Leaf)) { throw 'Capture incomplete: missing COMPLETE marker. Keep incomplete directory.' }
    if ((Get-Content -LiteralPath $Marker -Raw).Trim() -ne 'sf-counterfactual-holdout-1') { throw 'Capture completion marker invalid.' }
    Write-Host "SF_CF_WRAPPER: PASS $($NewRuns[0].FullName)"
} finally {
    Pop-Location
    Remove-Item Env:SF_CAPTURE_WORKTREE,Env:SF_CAPTURE_COMMIT,Env:SF_CF_SPLIT,Env:SF_FREEZE_SHA -ErrorAction SilentlyContinue
}
