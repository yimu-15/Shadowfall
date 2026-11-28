# SF-P3-004 v0.3.0 release candidate
Baseline: v0.2.8 plus Hotfix 01 (dce7317). Existing 16 suites unchanged; new release_smoke 48 checks; total expected 885. Godot execution and GUI verification are pending on Windows.

- Verify legacy save migration and difficulty choice, actual incoming damage, normal balance unchanged.
- Verify window sizes/fullscreen and persistence; game volume changes preserve display preferences.
- Verify death pause, no save on death, reload confirmation, restored state and no save case.
- Verify F9 in live town, forest, dungeon combat; keep conditions stable per sample; capture SF_PERF JSON. Record GPU, window size, difficulty, active enemies and area separately. Static memory monitor is not process RSS.
- Export with matching Windows x64 Godot release templates. Run exported EXE outside project (keep PCK adjacent), new game, save, quit and continue, including a full progression playthrough before release acceptance. No engine runtime installation needed. Export is unsigned.
- Keep difficulty normal, fixed 960x540 window and identical engine/font/render config for later formal research baseline; diagnostic FPS is not scientific evidence. No experimental fault injection or dataset yet.
