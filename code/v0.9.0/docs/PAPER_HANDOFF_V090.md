# Paper handoff: visual action-conditioned semantic verification under partial observation

Scientific reference: v0.7.2, not the v0.9.0 engineering tag. The latter adds deployment and presentation validation without refitting. Do not reinterpret a verification decision as action generation or NPC intelligence.

## Scientific protocol (from SF-P5-009 acceptance)
Development-only fitting: 1,200 samples; formal holdout: 4,800 controlled samples, contexts 6–17; smoke: 400, context 18; four layouts, five representations, eight priors, four cost settings, 160 active/static table pairs. Primary: constraint_vector / active_gate, uniform_p0.5, C0, risk_plus_prebag, compared with observation-free reject. Paired context bootstrap 2,000, seed 20261125. Layouts 2/3 are novel combinations, not unseen games or item identities. Costs are hypothetical. This is protocol scope; retrieve original scientific result tables, prediction and evaluation reports and actual CIs before writing results. No private-label read is performed for release.

## Engineering evidence usable as a separate deployment section
- C: 64 paired public samples, both services match frozen reference, 384/384 behavior field comparisons; not accuracy or complete holdout parity across OS.
- E: 1,536 repeat sessions, 24 groups, 9,216 measured business requests. Linux peak measured throughput 15.615 sessions/s at 2 clients; same-concurrency advantage 34.78% at 1 client, on this host only. Report latency and saturation, preserve tail outlier. No IID inference on repeats.
- D: real idle TTL on two services; three explicit Linux SIGKILL / manual start trials, old session invalidation, Windows isolation and new frozen replay. No automated HA.
- Live: four actions × two layouts, same Godot renderer on Windows sending to either backend; 32 logged PNG hashes matched, 8/8 decisions matched; all operations committed, 4/8 confirmed and 4/8 abstained per platform. This is not two independently rendered OS environments or 100% task accuracy. Historical live wall medians 209.071 / 217.9785 ms (Win/Linux); do not confuse with preloaded throughput test.
- UI regression: 64 logged frame hashes matched across 16 new sessions versus historical records; no additional independent scientific samples. No raw PNG bytes uploaded for independent verification.
- ONNX benchmark is a separate encoder microbenchmark, not production engine optimization.
- Game: 17 suites / 885 checks; 95 client checks, 9 audit tests. Offline EXE startup with both ports closed; full manual offline gameplay not recorded.

## Before paper submission
Obtain exact frozen P5-009 evaluation outputs, independent test label handling / evaluator provenance, method equations, primary/secondary tables, context-level paired intervals, baseline configurations and failure analysis. Use existing results only. Do not infer effect sizes from protocol or deployment PASS markers. See release evidence index for exact engineering runs. Preserve negative findings, reject outcomes and untested generalization boundaries.
