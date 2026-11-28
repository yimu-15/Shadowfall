# Research contract (v0.1 draft)

## Implemented
- ResearchGateway is disabled by default and never writes to disk in v0.1.
- Executed attack intent (after cooldown validation) and resolved outcome use a shared action_id within one scene instance. Cooldown-rejected requests are not yet collected.
- Public channel contains action type, aim vector, action ID, physics tick and monotonic process timestamp. Private channel contains outcome, player state and hit count.
- Attack outcome in this prototype means at least one enemy actually received positive damage. It does not mean that an animation played.
- No screenshot collection, public dataset, fault injection, or Python service is implemented in this version.

## Required for Phase 4 (not yet implemented)
- Transaction flow: requested -> validated -> committed/rejected -> presentation. Keep requested actions including rejected requests; log commit status separately from presentation.
- Use episode-scoped opaque identifiers. Join with private records only in the evaluator. Remove seed, bug_type, paths or identifiers carrying label information from model inputs. Whitelist public fields; never give model process access to private directory.
- Create independent seeded RNG streams for gameplay, appearance, and experiment interventions. Fixed physics ticks and controlled action playback. Record build hash, engine version, renderer, frame size and clock.
- Capture actual viewport output after rendering (RenderingServer.frame_post_draw), associate each frame with its actual observed tick and monotonic capture time; do not claim synchronous frame/tick alignment without checking it. Use a fixed observation window and no synthetic composites.
- Implement normal play as default. Fault plan requires explicit experiment flag and must not persist into normal saves.
- For observationally equivalent pairs, replay identical public action requests and freeze/mask presentation through the observation window as required. Compare decoded RGB frame hashes for every corresponding frame, plus action records with normalized relative timestamps. Ensure opposite truth labels. If hashes differ, report near-equivalence rather than exact equivalence. Never overwrite frames with another run's output.
- Keep paired runs and shared scenario/seed families in the same split. Balance opposite labels within equivalence classes. For balanced exactly equivalent pairs, deterministic forced prediction accuracy is at most 50% on that subset; not a bound on general gameplay. Evaluate abstention via risk-coverage and calibration on a held-out split.
- Separate training/validation/test. Private labels may be used by authorized training/evaluation code, never inference input. No real datasets or results exist yet.

## v0.1.1 amendment (candidate)
- Attack intent is emitted at start of windup; truth only at actual impact or cancellation by lethal player damage. Aim is locked; no concurrent attack/roll. Rejected requests and scene-reload cancellation are still not recorded; do not use this gateway as a complete dataset logger.
- Accepted roll emits a separate action ID and immediate true label after stamina debit and state entry. This label means a committed roll, not successful avoidance or actual displacement. Rejected rolls remain unlogged.
- True snapshot includes stamina and maximum stamina. No truth values are added to the public payload. Research mode must remain fixed for the episode; enabling/disabling mid-action is not supported.
- Combat and spawn RNG streams are separately seeded; visual shake uses no RNG. Camera motion affects real screen-to-world mouse mapping; disable or standardize shake for controlled input replay. No claim of deterministic rendering or full episode replay yet.

## v0.1.2 cast semantics
`cast_skill` records accepted casts only. Public payload: slot (1 or 2), aim_x, aim_y. Truth: successful MP debit, cooldown assignment and effect dispatch (nova resolved or projectile created). `immediate_hit_count` describes nova damage; zero for bolt by design. Cast success is not eventual projectile-hit success. No projectile-impact task label yet. Rejected requests, frame alignment, persistence and fault injection remain deferred. Use no raw internal state or event result in inference.

## SF-P1-004: inventory requests and outcomes
- `pickup`, `equip`, `unequip`, `use_potion` record a public request before validation, including rejected requests reaching these methods. Public payload contains only action/selected index or equipment slot/quick key, not resolved drop ID, contents, gold or outcome.
- One private truth record per request with the same action_id. Use joins by action_id, NOT row position: delayed attack truth can arrive after a later rejected inventory request.
- Pickup success = atomic bundle claim and gold/item transfer. A full bag rejects item bundles without consuming gold or item; gold-only bundles remain collectable.
- Equip/unequip success = transfer or swap and corresponding effective stat update. Potion success = actual positive HP restoration and exactly one item consumed. Full HP, death, absent potion, busy state and capacity rejections preserve state.
- Private snapshots extend existing combat events with inventory state. Loot RNG is separate (1731); deterministic sequence alone is not full replay determinism. Enemy kill/drop creation, gold changes and rejected attack/skill intents are not yet independently logged. No screenshot collection, fault injection or disk dataset writer is enabled in this release.

## SF-P1-006: commerce and discard (candidate)
- Temporary remote merchant: BUY and SELL panels share inventory and a fixed price table. `buy` request exposes only `shop_row`; `sell` and `drop_item` expose only `slot`. No gold balance, resolved ID, success flag or price is present in public requests.
- One private result per request reaching the corresponding world method, including invalid row, insufficient funds, full bag, wrong panel, busy/dead state and empty-slot rejection. The private post-state includes `transaction_item_id`, `gold_delta`, `created_drop_id` (-1 unless a drop was created), and existing inventory snapshot. `action_id` joins public and private events.
- Buy success = one catalog item added and exact authoritative price debited; sell success = one bag item removed and exact resale price credited. Equipped items must first be unequipped. No buy/sell loops can generate profit under this fixed price table.
- Drop success = transfer one bag item to a newly created ground bundle with zero gold. Re-pickup is a distinct action. Drop does not advance loot RNG or create gold. Rejected transactions do not mutate gold or inventory.
- This is a synchronous single-threaded game transaction, not a durable database transaction. No saves, merchant NPC, screenshot capture, fault injection or dataset writer yet. Research remains off by default.

## SF-P1-007 navigation
Static interior obstacle geometry is now part of the rendered world and collision model. Preserve map/version identity in future episode metadata. Existing attack/cast/roll/item labels are unchanged: a blocked attack may legitimately miss; cast acceptance remains distinct from damage. Navigation consumes no RNG and does not create public hidden-state fields. Record navigation settings in private experiment configuration when formal capture is added.

## SF-P1-008
`skill_purchase` public payload contains only `row` (0 unlocks skill 3; 1..6 alternate damage/range for skill slots 1..3). Private truth contains gold delta, independent copied rank/unlock arrays and existing state. Cast truth remains committed cast, not eventual hit. Weapon effects are actual combat mechanics, not faults; projectile parameters/weapon captured at cast. Wave HP and gold rules change with version; do not pool versioned experimental samples without recording configuration. Visual effects do not draw gameplay RNG. No fault injection or screenshot capture added.


## SF-P2-001: persistent regions and automatic pickup
- `adventure.tscn` is the normal game entry. `forest.tscn` remains the legacy arena fixture, with existing manual transaction seams for regression tests only. Normal gameplay routes E to NPC/portal/rest interaction; `collect_nearby_loot()` runs in the physics loop. Inactive region actors and wave timer are frozen; player and progression objects are retained. Transient projectiles are removed on travel; no projectile hit label is fabricated.
- `auto_pickup` is a distinct system-triggered event (not a user key action). Public payload is empty; emitted only for eligible transaction attempts, not every idle scan. Private state includes `pickup_drop_id`, `pickup_gold_delta`, `pickup_item_id`, `pickup_bundle_complete`. When bag full, collecting coins alone is success for the coin transfer, NOT complete bundle success. A later item-only collection is a separate event with zero coin delta. Legacy `pickup` still means atomic whole bundle in the historical test seam. Do not merge the two success semantics without an explicit task definition.
- `travel`: accepted portal interaction exposes destination ID only; truth includes region_id and committed state. `rest`: valid rest-point request, outcome means at least one resource actually increased. Out-of-range or blocked interactions do not produce travel/rest events. NPC opening is not a transaction. Region ID is also added to private snapshots. Research gateway disabled by default, no screenshot/fault/data writer yet.

### SF-P2-002
`exploration.tscn` is the new normal main scene. Old arena and small adventure scenes remain regression fixtures; report scene and build version with future captured episodes. Camera follows player and clamps to 960×544 map, so image-space coordinates are not world coordinates. Minimap is a visual observation, not an inference-accessible private snapshot. Camp discovery, timer, respawn and chest opening are deterministic, with no extra gameplay RNG draws for spawns. Enemy HP and gold use camp rank rather than a global wave; existing kill loot RNG remains unchanged. `open_chest` labels actual creation of a single ground reward, and `auto_pickup` labels acquisition separately. No fault injection or dataset capture yet.

### SF-P2-003
`dungeon_adventure.tscn` is the new main scene; historical scenes remain test fixtures. Dungeon gates are real colliders and navigation blockers, removed when a room is cleared. Entry requires two distinct cleared forest camps, not two repetitions. Fixed room rank and chest configuration consume no new RNG; normal kill drops still use the existing loot RNG. Region travel preserves player state and parks inactive enemy/wall nodes; projectiles clear. Explicit `try_dungeon_travel` requests pair success/rejection with private post-state; public payload only destination. `open_dungeon_chest` labels one reward bundle creation, not pickup. Boss seal is a read-only preview, not a boss encounter. No screenshots, faults, saved games, or formal datasets yet.

### SF-P2-004 quest transactions
`quest_accept` and `quest_claim` public payload contains only stable `quest_id` (empty for invalid row). Each valid operation request emits one private truth record for success/rejection when enabled. Accept success means an available quest is marked accepted; claim success means eligible quest is marked claimed, its configured gold credited and XP granted through ordinary level progression. The private snapshot includes `quests` (status, clamped progress, target per ID), `quest_gold_delta`, `quest_reward_xp` (nominal XP granted, not residual level XP delta). Goals derive from world counters; no public objective-completion label or new RNG. Quest journal viewing is not an action transaction. No screenshot capture/fault injection added. Old scene modes have no quest snapshot.

### SF-P2-005 arsenal
Weapon profiles change normal attack reach, arc, windup and recovery; the staff chooses the nearest visible aligned enemy (stable enemy ID tie-break), so its attack truth still reflects actual immediate hit(s). Sword wave uses the existing swept-ray projectile and snapshots weapon, damage and range; cast truth means committed MP/cooldown, not eventual collision. Life drain uses actual HP removed per target and normal healing cap. New weapons use previously gold-only loot roll intervals; RNG draws remain unchanged. Only new main scene enables 12-slot inventory, potion stacking, extended shop and six-skill progression; legacy scenes remain regression fixtures with the earlier 8 slots and 3 skills. Private snapshots include aligned `inventory_quantities`. Public request schemas and transaction success definitions otherwise unchanged. No fault injection, screenshot capture, data writer or disk saves.

### v0.2.5 presentation version
The optional polished scene adds visual art, window-resolution canvas rendering and local sound cues without changing action contracts, labels or gameplay RNG. Audio request counters and settings are cosmetic, not part of the public observation or private authoritative state. Audio is not part of the planned RGB-only verifier input. Freeze rendering configuration (scene, window/viewport size, font/fallback, renderer and presentation version) within future paired RGB experiments; do not pool old and new renderings as if pixel-equivalent. Headless checks validate state and cue routing, not actual pixel identity or audible output.

### v0.2.6 Boss encounter
`boss_start` records only an empty public request; private truth is success iff a unique boss instance was created. The boss snapshot (only in boss mode) contains started/defeated/summoned/reward_drop_id and active HP, stage, pattern, warning/transition time and sequence. Defeated snapshot is canonical (0 HP, stage 3). Attack/skill labels retain their existing semantics; phase caps affect actual applied damage, not displayed nominal damage. Summons, phases and fixed boss reward consume no gameplay RNG. No disk logging or fault injection.

### SF-P3-002 ending
The final objective derives from the actual committed `boss_defeated` flag, never from the visual HP bar. Prerequisite is chapter three claimed; boss victory alone is not story completion. Eligible `quest_claim` commits gold, nominal XP and one frozen completion summary before private truth is emitted. Viewing or closing the ending does not grant rewards, consume RNG or emit research transactions. Legacy fixtures retain the prior quest definitions and snapshot schema. Timing is simulation time and is a private summary value, not an inference input or measured wall-clock benchmark. No screenshot collection or faults.

### SF-P3-003
Disk checkpoints are opt-in to the new adventure scene. Saving is prohibited when the research gateway is enabled. Save/continue/settings are not dataset actions. A checkpoint preserves durable gameplay state and exact signed 64-bit RNG states (decimal strings), not a deterministic mid-frame simulation snapshot. Restore rebuilds navigation and entities without issuing reward transactions; pending combat warnings, route caches, projectiles and cosmetic feedback are excluded. Do not treat a checkpoint reload as a paired observational-equivalence experiment. Historical scenes retain their prior behavior and remain isolated from player saves.

## v0.3.0
Formal research fixes normal difficulty; the save-adventure private snapshot records difficulty. Public event payloads are unchanged. Diagnostics are disabled when research is enabled and are not evidence of algorithm performance. Freeze engine, viewport/window settings and source commit after release acceptance.

## SF-P4-001 pilot
Explicit CLI runner only (see SF-P4-001_ACCEPTANCE.md). Three allowlisted action types, six controlled trials, actual viewport PNG endpoints. No fault injection, no formal experiment, no equivalence assertion. Private raw event timing and true state separated from public rows; IDs/paths/order not inference features. No changes to runtime gateway or production gameplay. Private run metadata and evaluator output are not public observations.

## SF-P4-002 fault pilot
See SF-P4-002_ACCEPTANCE.md for the proposed eight-mode post-commit rendering taxonomy and clean control. Only real buy(0) transactions, 18 fresh trials. Private clean post references and fault IDs are evaluation-only. The stale-frame intervention replays the same trial's real pre image through a new render, not a new observation of committed state. No equivalence assertion; preconditions differ. State and RNG invariance checked around presentation overlay. No changes to production scripts or earlier capture protocol.

## SF-P4-003 equivalence pilot
See SF-P4-003_ACCEPTANCE.md. Controlled composition of a pre-action eligibility ROI mask and same-trial stale-frame replay. Equal visible initial gold, occupied slots and potion total; different legal hidden potion stack allocations change actual buy eligibility. Six balanced pairs across three gold values and two potion totals. Both unmasked endpoints private; only action and decoded observed endpoints are model features. Require exact cross-label RGB equality, not approximate similarity, and audit outside-ROI equality. Finite empirical error bound only, no natural ambiguity/generalization claim. No production behavior changes.

## SF-P4-004 candidate
Single-action controlled factorial expansion; context-wise fixed split, reject cross-context RGB endpoint duplication, no historic pilots pooled, separate smoke/formal profiles, no test supervision exported. Exact observed equality only for audited composite pairs. See SF-P4-004_ACCEPTANCE.md.
