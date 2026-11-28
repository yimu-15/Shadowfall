# SF-P5-003 — Development probability calibration and uncertainty

Base: fc6a94d / v0.5.1. Frozen dataset: dataset_formal_212e52c63b01c15b2da87f657be6dd6b. Inputs: exact accepted baseline_runs/dev_19b6491b13ec441c86da7ef2cec9706a and deep_runs/dev_cee61524e82346c894f867262d7ded8a. No test manifest, private truth, evaluator audit, model deserialization, training image reads, recapture, or model retraining. Uses only calibration public manifest, its authorized supervision and RGB frames, prior reports and calibration prediction files. Prior source metrics and calibration manifest/endpoint hashes must match. Does not change existing code or historical outputs.

## Protocol

- Group using SHA-256 of pre-frame HP HUD RGB crop at physical coordinates x=[16,312), y=[32,80). The known fixture varies HP by context; no pre-observation intervention touches this crop. This is a public-image-derived grouping proxy, not an independent private context-ID join. Require 15 groups, 40 samples/group, 20 positive and 20 negative, 19 unique ordered RGB observations/group, no exact RGB endpoint across groups. Fail closed if any check fails; no random-row fallback. Fold assignment: sort by SHA256(protocol + ':' + group digest), round-robin across five folds, 12 groups (480 rows) fit / 3 groups (120 rows) held out. All predictions preserve exact observation equality and all original labels/counts. No group digest, ID, image path or hidden metadata is passed to calibrator features.
- Four variants per model: raw native probability (or sigmoid of SVM margin as a heuristic only), regularized Platt scaling (C=1, affine logit/margin), positive temperature scaling (T in [0.05,100], minimize NLL), increasing isotonic regression (clip extrapolation). Native probabilities clipped to [1e-7,1-1e-7] for logit/NLL only. For SVM, operate on decision margin. Majority uses the saved hard probability; no change to historical baseline. HOG-SVM results are exploratory because source fit warned about convergence. No new solver fit of base models.
- All calibrated metrics are pooled out-of-fold development estimates. Raw is unchanged score transform, not a fitted calibrator. Binary decision p>0.5, tie negative. ECE10 uses 10 equal-width positive-probability bins, not top-label ECE. Brier, clipped NLL, mean binary predictive entropy (bits), AUROC, accuracy, confusion matrix. Confidence=max(p,1-p); risk-coverage accepts confidence ties as a block; AURC right-step integral over attainable coverages. No zero-coverage risk assigned. Pooled OOF scores from different folds may shift ranks; model selection on these scores does not provide independent generalization evidence. No statistical independence assumption.
- Output 44 model/method rows, 44 OOF JSONL prediction files, fold assignments, reliability bins, risk-coverage curves, fitted fold parameters, source hashes, metrics and COMPLETE. Every run uses a new UUID directory. Never use OOF parameters as a final deployed model; refit on approved calibration data only after method freeze. No test evaluation in this round.

## Run

From project root in existing Shadowfall Python environment:

```powershell
python .\tools\vision\test_calibration.py
python .\tools\vision\calibration.py
```

Expected: 15 unit tests OK; `SF_CALIBRATION: PASS models=11 methods=4 rows=44 groups=15 folds=5 samples=600 test_accessed=false private_accessed=false path=...`. Actual metrics remain to be measured. Local synthetic tests do not verify grouping on actual game images.

Return report.json, metrics.csv, risk_coverage.json, reliability.json and console log. Do not send private or test data. Keep original runs and all derived outputs intact. Do not commit until review.

## Hotfix 01 — source metric numeric provenance

The historical sklearn Brier implementation may reduce float32 probability arrays in native precision. JSON stores the same values but the calibration reader uses float64. Source audit now recomputes the float64 NumPy and sklearn values and, only if all scores round-trip through float32 exactly, the sklearn float32 value. At least one candidate must match the historical metric within the original absolute tolerance (<1e-10). The chosen compatible arithmetic, all candidate values and the float64 delta are recorded in `source_brier_audit` and printed as `SF_CAL_SOURCE_BRIER`. This does not establish the original dtype when multiple calculations agree. All probabilities for calibration remain float64 and unchanged, the fold protocol is unchanged, and a mismatch still aborts without COMPLETE. Historical metrics are not overwritten. Three regression tests cover native float32, real mismatch and exclusion of lossy casts.
