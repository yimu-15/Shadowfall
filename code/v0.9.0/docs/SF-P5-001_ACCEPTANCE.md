# SF-P5-001 v0.5.0 — classical RGB development baselines

Accepted game-data source: `dataset_formal_212e52c63b01c15b2da87f657be6dd6b`, capture commit 4347610 (v0.4.3). Frozen split sibling `split_` + source name. Train 1800, calibration 600. The code deliberately never opens the test manifest, raw private directory, evaluator audit or smoke data. IDs are join/output keys only. RGB inputs only; action constant `buy` row 0. No OCR because actual screenshot layout has not been inspected for this round. Seven fixed models, no search: majority, signed/absolute color difference LR, tiled SSIM LR, RGB histogram LR, HOG linear SVM, compact fusion LR/RF. Standardization fitted on train only. RF fixed seed, depth 12, 200 trees, min leaf 2. SVM margin is not a probability; Brier is null. Native probabilities are uncalibrated. Calibration results are development scores, not final test results. No confidence interval or significance test without context clusters. Runtime metrics include feature extraction (cached, includes decoding) and batch model prediction separately, not end-to-end single-image latency.

## Run (PowerShell from repository root, Python 3.11 Shadowfall venv)
```
python -m pip install -r .\tools\vision\requirements.txt
python .\tools\vision\test_baselines.py
python .\tools\vision\baselines.py
```

New output directory `data/research/baseline_runs/dev_<random>` with `report.json`, `metrics.csv`, 7 fitted joblib files, 7 calibration prediction JSONLs, `COMPLETE` only on successful finish. Do not load untrusted joblib. Raw data and split files are read-only. The .gdignore at data/research excludes dataset PNGs from Godot import; do not remove old import artifacts in this round. Does not itself guarantee export security; verify export exclusion separately before a later game export. No OS-level security boundary; this is a restricted reader protocol. Manifest hashes and endpoint set hashes recorded as provenance, not checked against private evaluator file by training code. The exact-pair check applies within calibration; no claim about test data. Test fixtures are synthetic software checks only.

Acceptance: 8 unit tests OK; 7 models fit and evaluate, counts train=1800/calibration=600, no cross-split endpoint overlap, identical observations yield equal predictions and scores, report and COMPLETE written, no private/test access, source data unchanged. Return report.json/metrics.csv and console output. No test result expected at this stage.
