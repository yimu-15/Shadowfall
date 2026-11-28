# Reproducibility

Choose the version under code/ and restore files in a separate checkout of the corresponding commit. The v0.7.2 snapshot preserves the exact bytes in the frozen source manifest. The v0.9.0 snapshot is exported from its Git tag.

- Restore each directory in frozen_artifacts/ to data/research/ under its original name.
- Restore results/P5-009/predict_b99a0c011aa24b7c9d081657cb30ac53 to data/research/frozen_semantic_runs/predict_b99a0c011aa24b7c9d081657cb30ac53.
- Restore results/P5-008F-B/dev_de4c310c0a2940b4b651c7fe801b0816 to data/research/prior_adaptation_runs/dev_de4c310c0a2940b4b651c7fe801b0816.
- Restore results/P6/ at data/research/, preserving its run subdirectories.
- Restore the dataset directory and audit under data/public_manifests/ to data/research/.

Check SHA256SUMS before restoration. Python dependencies are recorded in requirements files under code/. The archived source directories are snapshots. Commands that validate Git provenance require a checkout of the original commit. Recomputing prediction and evaluation requires source image bytes and, for the evaluator, controlled access to private reference labels. Existing results can be examined directly from the included CSVs.
