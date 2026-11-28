# SF-P6-006-E — paired closed-loop deployment performance

## Scope
Keep frozen code, exact B2 image, C/D evidence, Windows native endpoint 8765 and
WSL Docker endpoint 8766 unchanged. Terminal A remains running; Terminal B owns
the WSL keepalive and drives all traffic. No external service, labels, model
changes, container restarts, or retries.

## Run
From the Windows repository root with Shadowfall Python active:
```
$ServerPid = (Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8765 -State Listen).OwningProcess
python -B .\tools\deploy\performance_candidate.py --windows-pid $ServerPid --smoke
python -B .\tools\deploy\performance_candidate.py --windows-pid $ServerPid
```
Run the second command only after smoke passes. The program verifies the
Windows listener, Docker identity, C/D hashes, frozen HTTP reference, and
public cohort before any measured load.

## Design
Smoke: first 8 cases, workers 1/2, one round, two platforms = 32 sessions,
4 groups. Formal: 64 cases, workers 1/2/4/8, 3 rounds, two platforms =
1536 sessions, 24 groups. Each invocation warms both platforms using first
8 cases once (16 additional unmeasured sessions). Reuse the unmodified
P6-005 stress.load and stress.one. Rotate worker order; alternate paired
platform order by round and position. No simultaneous platform load.
Measure engine, decision and complete times plus group wall/throughput.
Each session must match frozen action, all counters, full frame path and
cost, and be deleted. Group timings exclude resource sampler startup,
warmup, and file writes. The sampler runs concurrently during each load.

## Resources
Windows: listening Python process CPU time (user+kernel) and working set.
Linux: target container cgroup v2 cpu.stat usage_usec and memory.current,
read by a persistent helper outside the measured cgroup. Verify target PID
and identity. Capture pre/post and ~200 ms periodic samples, retaining actual
timestamps and scope. CPU one-core percent = 100 * delta CPU / delta source
clock. Memory sampled maximum is not exact peak. A formal group needs at
least one sample fully inside its capture window. Resource interval includes
health checks and boundary overhead, and is separate from load wall time.
Linux cgroup memory includes components beyond process RSS; do not compute
cross-platform memory savings or equate the two memory definitions.
Both are on a shared Windows/WSL host, no OS-causal claim. Health probes
remain enabled; no game rendering or peak capacity guarantee.

## Outputs and gates
Unique perf_smoke_* / perf_* directory under data/research/deployment_runs.
sessions.csv, resources.jsonl, groups.jsonl, preflight.json,
linux-sampler.stderr.log, report.json, COMPLETE. Report seals file hashes;
COMPLETE seals report. Failure leaves partial directory without COMPLETE.
Check 32/1536 measured rows, 4/24 groups, unique session IDs, 4 PNGs and
5 create+frame requests per session, timings monotone, both registries empty,
no process or container identity change, resource brackets/counters valid.
If any gate fails, preserve evidence and stop; do not run formal or retry.
Formal throughput is total sessions / sum group wall time; pooled quantiles
use raw rows, not averages of quantiles.
