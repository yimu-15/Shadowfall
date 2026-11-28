# v0.9.0 release evidence index

All numerical results below are from accepted historical reports and returned logs, not new measurements. Fixed 64-sample engineering set is reused; repeated sessions are not independent data. The final audit rechecks bytes and provenance on the user's machine.

| Evidence | Run ID / scope | Accepted result |
|---|---|---|
| P6-005 | load_93603941e05e408aa0106b9b09a268f1 | 768 sessions; 16 protocol probes |
| B2 | smoke_33d45c54fec54ae3a2006fc24e1e7296 | 8 paired fixed public cases |
| C | parity_fbdeabd89bed4ac4829407480ab50a12 | 64 pairs, 384 behavior fields matched |
| D | recovery_04716c8e95c344daae4532d51305117f | TTL both platforms; 3 SIGKILL trials |
| E | perf_8d8680c836df4e429d347996a9775e79 | 1536 sessions, 24 groups, 596 resource samples |
| B1 | run_adf0fde2ad55f9c77de4d91c66ec5578 | Windows live fixture 8 sessions, 32 frames |
| B2A | run_154438e86e1cccf196d0713eaba829ad | Linux live fixture 8 sessions, 32 frame hashes matched |
| UI HOTFIX02 | 2 original logs in showcase_hotfix02_* | 16 sessions, 64 frame hashes matched historical records |
| Player release | release_candidate_20261126-100320 | EXE/PCK; verified offline startup; full manual playthrough pending |

## Engineering performance
P6-006-E: 3 rounds × 64 cases per concurrency/platform. Throughput = 192 / summed group wall time; pooled P50/P95/P99 from 192 session measurements. Complete latency includes release, excludes setup/warmup. No hypothesis of universal OS speedup.

| Workers | Win sessions/s | Linux sessions/s | Win decision P50 ms | Linux decision P50 ms | Win complete P95 ms | Linux complete P95 ms |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 10.463 | 14.102 | 91.202 | 67.441 | 126.606 | 86.782 |
| 2 | 12.965 | 15.615 | 133.453 | 116.790 | 198.739 | 143.877 |
| 4 | 13.914 | 15.536 | 240.947 | 218.883 | 342.647 | 287.531 |
| 8 | 13.664 | 15.451 | 469.340 | 426.834 | 658.530 | 562.590 |

Windows process working-set sampled maximum 157.88 MiB; Linux cgroup sampled maximum 276.50 MiB; different accounting scopes, no percentage comparison. Three manual-start-to-ready times: 5.094, 3.032, 3.016 s. TTL check bracket ≈280–305 s, lazy cleanup, not a background timer. No automatic recovery claimed.

P6-004 encoder-only FP32 CPU ONNX benchmark: ResNet18 B1 11.5419 → 6.58795 ms; MobileNetV3-Small B1 3.8976 → 0.9905 ms (P50). Not the production verifier or end-to-end speedup. Original benchmark run bench_6e31410d6558456f83aa01d1b608ec42; report SHA cb583ecc61291552a155a63b4944ce755f2397b69d43c0fe545bf7fbf0977f9c. This entry is inherited from previously accepted results; C audit below does not re-open its raw files.

## Player artifacts
- Shadowfall.exe: 109268480 bytes; D34D36F3BE1A6C49C56525AE86469B92E4F417DDF0B43CF00DD80C385C4B0562
- Shadowfall.pck: 263244 bytes; F6C5A2EA4C0E8848D0F13319A0639040531410F399E8FFAFE674099F5018D65F
- PLAYER_GUIDE.md: 1888 bytes; CF2CEAD20749CC91AE93A7F8C8AEBF87E46E0C674849810F7839B380BDA22F26

## Fingerprints
Frozen reference v0.7.2 c7ced5886ea37d7393a5993a6f494b30faecc9aa; engineering base v0.8.4 9f4f0f61de8e8a4e07b291d352c514e7cd801199.
Freeze SHA256 6f15e0ae32d4ba39c00f4860c5d9b294171e5e6f52dde40aa213f86629e4e5fa.
The final audit report binds all original B2–E evidence and source hashes, both live runs, both exact UI log hashes and release artifacts. The historical A audit has a deliberately narrower pre-addition Git scope; use the final C audit for the expanded candidate.
