# Proposed dataset layout (Phase 4, not emitted in v0.1)

```
data/
  public/
    images/<opaque_episode_id>/<frame_index>.png
    episodes.jsonl
    actions.jsonl
    frames.jsonl
    manifest.json
  private/
    truth.jsonl
    experiment_config.jsonl
    split_manifest.json
```

| File | Required fields |
|---|---|
| public/episodes.jsonl | episode_id, task_id (neutral opaque ID), observation_mode |
| public/actions.jsonl | episode_id, action_id, action_type, tick, timestamp_ms (relative to episode), public_payload |
| public/frames.jsonl | episode_id, action_id, frame_index, screenshot_path, tick, timestamp_ms |
| public/manifest.json | schema_version, game_build, image_size, clock, capture_protocol |
| private/truth.jsonl | episode_id, action_id, true_outcome, before_state, after_state, commit_tick, visible_evidence (audit annotation only) |
| private/experiment_config.jsonl | episode_id, seed, bug_type, scenario_id, pair_id, fault_parameters |
| private/split_manifest.json | episode_id, split, family_id |

`visible_evidence` is a human/evaluator annotation, not an inference feature unless it is separately derived solely from public frames under a registered protocol. Dataset reader exposes only images and allowed action data; public task_id and episode_id are join identifiers, not model features. Ground truth evaluation is a separate process. Screenshot hashes and public action equivalence are audited per pair.

## v0.1.1 amendment
The attack observation tick precedes the outcome tick by the windup (unless canceled by death). Join by action_id, not timestamp equality. Roll observation payload direction_x/direction_y is the accepted direction; truth represents committed roll state and stamina debit. Rejected requests are not recorded in this prototype. The eventual dataset contract remains unchanged.

### v0.1.2 additions
Private snapshot: `mp`, `max_mp`, `skill_slot`, `skill_cooldown`, `immediate_hit_count`. Public accepted action `cast_skill` has slot and aim only. Existing attack and roll semantics are unchanged. No disk dataset emitted yet.

## SF-P1-004 provisional in-memory fields
Private state adds `inventory_items` (8 ordered stable IDs, empty string for empty slot), `gold` (integer), `equipped_weapon`, `equipped_armor` (stable IDs or empty string), `potion_count`, `base_attack`, `attack_damage` (effective) and `defense`. Public `pickup` payload is empty; `equip` uses zero-based `slot`; `unequip` uses `equipment_slot`; `use_potion` uses `quick` and requested `slot` (-1 for quick key). Never pass private fields into the inference process. These are in-memory event extensions, not an emitted dataset.

## SF-P1-006 commerce extension
Public `buy` payload: `{"shop_row": 0}` (zero-based stable stock order). Public `sell` / `drop_item` payload: `{"slot": 0}` (zero-based bag slot). Private truth state additionally includes `transaction_item_id` (resolved stable ID, empty for invalid target), `gold_delta` (signed integer, zero on rejection/discard), and `created_drop_id` (integer, -1 unless a ground bundle is created). Private fields must not enter inference. These are in-memory signals only; no dataset has been collected.

SF-P1-008 adds action type `skill_purchase`, public payload `row`, private state `skill_unlocked` (three booleans), `skill_damage_rank`, `skill_range_rank` (three integers each), and for skill purchases `gold_delta`. Existing IDs and truth semantics remain stable. Version-specific wave scaling and gear effects are normal game rules.


### SF-P2-001
New private `region_id` (`town`/`forest`), `pickup_drop_id`, `pickup_gold_delta`, `pickup_item_id`, `pickup_bundle_complete`. New event `auto_pickup` with empty public payload; system-triggered and distinct from legacy `pickup`. `travel` has public destination; `rest` empty payload. No new public hidden fields. See research contract for precise semantics.

### v0.2.1 exploration
- `open_chest` public payload: `chest_id` (zero-based camp index); private `true_outcome` means one-time chest reward bundle created, NOT inventory acquisition. Private state adds `created_drop_id` (-1 on rejection). Auto pickup remains independently labeled.
- Normal exploration scene private snapshots add `exploration`: `visited_cells`, `camp_clears`, `camps` (deep-copied phase, timer, remaining, clears, discovered, opened). `region_id` is unchanged. No camp state is added to public payloads. Older scene snapshots unchanged.

### v0.2.2 dungeon
- `region_id` additionally supports `dungeon` in the new main scene. `travel` public destination may be `dungeon` or `forest`; explicit dungeon travel requests reaching `try_dungeon_travel` include rejections, with paired truth.
- `open_dungeon_chest` public payload `room_id` (0-based); true means one ground reward created. Private `created_drop_id` (-1 on rejection). Inventory acquisition is still a separate `auto_pickup` event.
- Private new-scene snapshots add `dungeon`: `rooms` (deep copied phase/remaining/opened), `rooms_cleared`, `boss_gate_unlocked`, `discovered_rooms` count. No new hidden state is public. Historical scene snapshots unchanged. No on-disk dataset.

- v0.2.3: `quest_accept`, `quest_claim` request payload `{quest_id: string}`. Private state `quests` maps stable quest IDs to `{status,progress,target}`, plus `quest_gold_delta` and `quest_reward_xp` for quest requests. `true_outcome` is the actual accept/reward commit; objective readiness alone is not a claim.

### v0.2.4 arsenal
- `arsenal_adventure.tscn` extends the story scene. In this mode the private `inventory_items` array has 12 slots, and `inventory_quantities` is a parallel integer array (0 for empty, 1 for gear, 1–5 for potion stacks). Historical fixtures retain 8 slots and unit quantities. Every buy/sell/drop/use/auto-pickup transfers one unit; a full bag with a nonfull potion stack is still eligible. Existing public payloads unchanged.
- Skill rank/unlock arrays have 6 entries in arsenal mode (3 in legacy). Existing purchase row IDs 0–6 unchanged. Rows 7–15 are three consecutive unlock/damage/range triples for skills 4–6. Public cast slot stays one-based; sword wave is a projectile cast, not a hit label. Life drain heals floor(0.25 * applied damage) per target, not nominal damage. All damage and resource outcomes remain private.
- Three new stable weapon IDs: `iron_greatsword`, `ember_staff`, `dusk_twins`. Record build/scene identity before pooling episodes. No on-disk capture.

### Presentation metadata (planned collection)
Record presentation version, render mode, logical viewport and actual capture resolution, OS font/fallback and renderer in future dataset run manifests. v0.2.5 adds no fields to public events or authoritative truth records. Audio is not a verifier observation channel in the RGB-only protocol.

### v0.2.6
Action `boss_start`, public payload `{}`. Private state `boss`: `started`, `defeated`, `summoned`, `reward_drop_id`; active instance additionally `hp`, `max_hp`, `stage`, `pattern`, `warning`, `transition`, `sequence`. On defeat canonical HP=0, max_hp=600, stage=3; no active timing fields. Fields absent in legacy scenes.

### v0.2.7
Final quest ID `main_dawn` uses existing `quest_accept` / `quest_claim` request schema. Only ending mode adds a private `completion` dictionary: empty until final claim succeeds, then `elapsed_seconds`, `level`, `kills`, `gold`, `camps`, `rooms`, `visited`, `exploration_percent`, `quests_claimed`, `quests_total`, `boss_defeated`. Values are frozen immediately after reward commit, not live postgame counters. Elapsed seconds are floor of simulation delta accumulated before first completion (including panel time). No additional public fields or ending-view transaction. No disk data writer.

SF-P3-003 checkpoint JSON is a private local game file, not a dataset record. Never expose it, its checksum, restored true state, or save/backup status as inference features or join metadata. No new research action IDs introduced.

## v0.3.0
Private save-adventure state includes `difficulty` (easy/normal/hard); absent legacy checkpoint field means normal. No new public event fields. Performance diagnostics are separate console outputs, not dataset truth.

## SF-P4-001 pilot (sf-pilot-1)
`data/research/pilot_<opaque>/public/observations.jsonl`: sample_id (128-bit random hex), action {type,payload}, frames [pre path,post path]. `public/frames/<id>/{pre,post}.png`: actual viewport RGB pixels. `private/truth.jsonl`: same sample_id, fixture, expected (assertion only), raw request, raw truth, before/after state, enemy snapshots, manual step count, capture metadata (actual tick/time, dimensions, PNG/RGB SHA-256), RNG states encoded as strings. `private/run.jsonl`: engine/configuration metadata. COMPLETE marker required. Public rows sorted by random IDs; row order, file paths, capture metadata, seeds and private truth forbidden as inference features. Only authorized evaluator joins by ID. No formal split or exact-equivalence claim.

## sf-fault-pilot-1
Public schema unchanged from sf-pilot-1 (opaque ID, allowlisted action, two image paths). Private row adds fault_id, committed and after snapshots, rng_before/rng_committed/rng_after as decimal strings, and reference metadata (private/reference/<id>.png). Each run has 18 rows and COMPLETE only after capture and manifest writes; offline audit required separately. 36 public and 18 private PNGs. Public inference must not receive reference images, labels, fault IDs, private metadata, paths/IDs or record order as features. See SF-P4-002_ACCEPTANCE.md.

## sf-equivalence-pilot-1
`equivalence_<opaque>/` has 12 public rows, 24 public PNGs and 24 private clean reference PNGs. Same public row schema as prior pilots. Private row has sample_id, pair_id, context {gold,potion_total}, expected, request, truth, before/committed/after, capture [pre,post], references [clean_pre,clean_post], rng_before/rng_committed/rng_after. Reference paths `private/reference/<sample_id>_{pre,post}.png`. Private run metadata includes mode `masked_eligibility_own_pre_replay`, pairs, count, environment and supplied commit anchors. Require COMPLETE and offline audit; no pair IDs or context metadata in public rows. Inference cannot consume identifiers/paths/order/timing/metadata/private references. Group by exact action + decoded RGB endpoints when designing future splits.

## SF-P4-004
Raw `dataset_<profile>_<id>` public rows retain P4-003 allowlist. Private rows add fault_id and context index/gold/hp/potion_total. Both clean endpoints private. Sibling split manifests reference raw public frames; train/calibration supervision separate, test truth private. See acceptance protocol.
