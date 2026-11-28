# SF-P4-002 — post-commit visual fault pilot (v0.4.1 candidate)
Production v0.3.0 is unchanged. The original eight category names were not available in the supplied protocol; this is a proposed operational taxonomy, not a claim of prior agreement. Eight explicit research-only rendering interventions plus clean control, each crossed with two real buy(0) outcomes (40 or 0 starting gold). 18 trials, 36 public images, 18 private clean post-reference images, 54 PNGs total. No other actions yet. Positive/negative preconditions are visible, so neither opposite-label equivalence nor a hard ambiguity benchmark is established.

| ID | Post-commit rendering intervention |
| --- | --- |
| clean | No overlay drawing |
| receipt_missing | Occlude receipt footer |
| false_success | Display success receipt regardless of true outcome |
| false_failure | Display failure receipt regardless of true outcome |
| stale_balance | Overlay actual pre-action gold in shop header |
| stale_occupancy | Overlay actual pre-action occupied-slot count |
| panel_occlusion | Opaque shop panel mask |
| dim_display | Full viewport black translucent overlay |
| stale_frame | Replay this trial's actual pre-action rendered image as a texture in a fresh viewport draw |

For stale fields and forced feedback, some outcome/control combinations have no semantic contradiction: this is intentional factorial crossing, not 16 wrong labels. Overlay styling differs even when the value is correct. Stale frame is a deliberately replayed observation, not a fresh view of the committed state; record whether its decoded RGB exactly matches the original pre-frame, do not require equality or claim cross-label equivalence. No copying across trials. No hidden state mutations by fault layer. All labels use original transaction; validate actual potion/gold delta, copied truth, unchanged committed state and three RNG states. Public schemas and IDs retain P4-001 constraints. Reference PNGs, fault IDs, metadata and true labels are private, never model inputs. IDs/path/order not features. Faults applied after clean post reference and before actual observed post render. Paused world; not real-time latency benchmark. SHA-256 verifies integrity, not provenance attestation.

Local test: run tests/fault_smoke.gd headless (58 checks). Run tools/research_fault_capture.gd with display, not headless. Run tools/research/validate_fault.py on exact fault_ directory. Expected 18 samples, 36 public frames, 18 private references, 16 changed post observations compared to clean reference, replay_rgb_matches measured not predetermined. If clean references differ from clean post or fault frames do not differ, audit fails; investigate rather than alter images. Inspect screenshots for all eight categories. Retain original pilot and player saves. No formal dataset or training. Git baseline supplied by caller; do not commit data/. Tests and tools excluded from production export.
