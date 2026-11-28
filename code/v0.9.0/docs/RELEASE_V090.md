# Shadowfall — v0.9.0 engineering release candidate

The player game remains v0.3.0; v0.9.0 refers to the research and engineering repository. This document supplements the historical README without modifying frozen sources. Final tag requires local C acceptance.

## Quick start (Windows)
Player: keep Shadowfall.exe and Shadowfall.pck together in `exports/release_candidate_20261126-100320`; open the EXE. See PLAYER_GUIDE.md. Both API ports were verified closed at offline startup. Manual complete offline playthrough was not documented.

Developer: Godot 4.7.2 stable, project `D:\Shadowfall`. Run `tools/test.ps1 -Godot <console exe>` or launch project. Research demo uses a separate merchant fixture and never reads/writes player saves. It is not included in the player EXE.

Terminal A (Windows service):
```powershell
cd D:\Shadowfall
& D:\PythonEnvs\Shadowfall\Scripts\Activate.ps1
$env:OMP_NUM_THREADS="4"
$env:OPENBLAS_NUM_THREADS="4"
$env:MKL_NUM_THREADS="4"
python -m uvicorn semantic_api:app --app-dir tools/research --host 127.0.0.1 --port 8765 --workers 1 --limit-concurrency 16
```

Terminal B (WSL, accepted container; retain the PowerShell job):
```powershell
if (-not (Get-Job -Name Shadowfall-WSL-KeepAlive -ErrorAction SilentlyContinue | Where-Object State -eq Running)) {
    Start-Job -Name Shadowfall-WSL-KeepAlive -ScriptBlock { wsl.exe -d Ubuntu -u shadowfall --exec /bin/sleep infinity }
}
wsl -d Ubuntu -u root -- systemctl start docker
wsl -d Ubuntu -u root -- docker --config /home/shadowfall/shadowfall_deploy/docker-cli start shadowfall-v090-semantic-1
curl.exe --noproxy "*" --fail --max-time 10 http://127.0.0.1:8765/health
curl.exe --noproxy "*" --fail --max-time 10 http://127.0.0.1:8766/health
$Godot = "D:\Tools\Godot\Godot_v4.7.2-stable_win64_console.exe"
& $Godot --path . --script res://tools/deploy/research_showcase_fixed.gd -- --linux
```
Use `--windows` instead of `--linux` for the native service. Do not resize the observation window; the client checks 960×540 before each transaction. Layout 0 produces confirmation and layout 2 abstention in the four accepted fixtures. The transaction is executed once; abstention is not operation failure.

## Deployment
Existing WSL2 Ubuntu 24.04, mirrored networking, Docker Engine, sanitized read-only snapshot, Python 3.11.9, 25 pinned Linux wheels, single Uvicorn worker, capacity 64 and lazy 300s idle TTL. Loopback only. Keep the WSL job running; stopping WSL stops the Linux service. See B2 acceptance and tools/deploy/ for original build protocol. Do not rerun `prepare_snapshot.py` using an existing directory; the original snapshot is pinned to v0.8.4. Do not rebuild for the release audit. No automatic restart, authentication/TLS, public exposure or production SLA is asserted. OS packages are not fully locked; a source clone alone does not reconstruct external frozen assets, Git byte identities, wheelhouse, or evidence.

## Architecture
Godot game / independent research merchant fixture → pre_bag and pre_shop RGB → real action → post_shop → requested inspect_bag or refresh_shop → FastAPI session adapter → frozen OCR, relational constraints, missingness-aware policy and risk decision. The API returns a verification verdict, not an instruction to perform a gameplay action. Algorithm service does not access private truth labels; engineering audit may record whether fixture operations actually committed. Normal game and research demo are separate.

## Release files and audit
See `RELEASE_EVIDENCE_V090.md`, `PAPER_HANDOFF_V090.md`, `CAREER_PORTFOLIO_V090.md`. Original failed UI attempts and diagnostics are retained for traceability, not recommended launch entrypoints. Keep raw run outputs and export files outside Git. Do not publish private labels or external datasets without separate review.
