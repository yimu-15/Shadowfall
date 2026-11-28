# SF-P6-007-A — v0.9.0 release evidence audit

Read-only gate, before release commit/tag. No replay, no training, no private labels.
Run in Windows project root: `python -B tools/deploy/audit_release_candidate.py`.
Keep both services and WSL keepalive running. On any mismatch stop; preserve evidence.
The exact snapshot and external B2_Evidence directory must remain in the previously used sibling backup folder.
The audit compares actual file bytes, not Git normalized line endings.
Do not commit raw data, wheelhouse, snapshots, or image archives.

## Accepted evidence

- B2: 8 paired public cases, 16 sessions, frozen behavioral parity.
- C: 64 paired public cases, 128 sessions, 384/384 field matches.
- D: real 300 s TTL on both platforms, three controlled SIGKILL and explicit restart trials.
  Manual start-to-ready median 3.032 s (range 3.016–5.094 s).
- E: 64 fixed public cases, 24 groups, 1536 measured sessions, 596 resource samples.
  Throughput is 192 / sum of three group wall times in seconds; latency quantiles pooled over 192 sessions.
  CPU is summed CPU time / summed resource bracket time; memory is max sample wholly inside group.

| Client concurrency | Windows sessions/s | Linux sessions/s | Windows complete P95 ms | Linux complete P95 ms |
|---|---:|---:|---:|---:|
| 1 | 10.463 | 14.102 | 126.606 | 86.782 |
| 2 | 12.965 | 15.615 | 198.739 | 143.877 |
| 4 | 13.914 | 15.536 | 342.647 | 287.531 |
| 8 | 13.664 | 15.451 | 658.530 | 562.590 |

## Limits

Public fixed cohort, no new accuracy claim; repeated sessions are not independent cases.
Windows native and WSL2 Linux container are configurations on one physical machine.
No causal OS speed claim, real gameplay throughput, saturation guarantee or SLA.
Memory scopes differ (process working set vs cgroup memory.current); sampled maxima are not exact peaks.
Health probes can trigger lazy TTL cleanup. Explicit restart is not automatic recovery.
Base image digest and Python wheels pinned; apt system dependencies recorded, not fully pinned.
WSL requires keepalive in this setup. Existing image and snapshot must remain unchanged.
Final game integration smoke and release commit/tag are separate gates.
