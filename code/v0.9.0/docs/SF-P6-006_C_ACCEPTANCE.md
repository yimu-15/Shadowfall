# SF-P6-006-C — fixed public cross-platform parity (candidate)

Use the first 64 opaque-ID ordered public cases from the existing accepted SF-P6-005 workload. Require exact cohort identity with its sealed report and first-eight identity with the sealed B2 report. Use the existing reference loader, which checks the public manifest, historical HTTP report and per-image ledger. No training, threshold changes, private labels, new holdout evaluation or retries.

One Windows and one Linux session per case; sequential paired replay; alternate which platform runs first. Require final action, bag/shop query counts, prebag reads, exact frame path and observation cost (absolute tolerance 1e-12) against the frozen reference and each other. Require 128 unique IDs, both pre/post health records identical to B2, zero residual sessions. Record processing_ns for diagnostics only; no speed claim. Failed runs have no COMPLETE. Do not overwrite any prior run.

Run from D:\Shadowfall using the existing Shadowfall Python environment with both accepted services running:
`python -B .\tools\deploy\replay_parity.py`

Return the new parity_* report.json, sessions.csv, COMPLETE, and full terminal log. No new Git tag until audit.
