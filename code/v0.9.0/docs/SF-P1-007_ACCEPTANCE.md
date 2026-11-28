# SF-P1-007 — v0.1.6 candidate: 精英怪、森林障碍与 A* 寻路

Baseline: v0.1.5 / 9ed8c7c (Windows acceptance: 215 checks passed). This candidate was authored without Godot runtime execution. All five prior test files are unchanged.

## Implementation
- Three fixed interior rectangular obstacles (tree thicket, rock, ruin) share the same geometry for visual drawing, layer-1 StaticBody2D collisions, and navigation. Bounds remain unchanged. Normal play includes obstacles; regression tests do not disable them.
- AStarGrid2D: 60×34 cells, 8 px spacing, four neighbors, Manhattan edge cost/heuristic, conservative 9 px grid inflation for 8 px body radius. Exact circle sweep checks against static rectangles use strips and corner circles; direct clear paths avoid grid search. Paths connect nearby visible grid anchors, guard every segment, and may skip visible intermediate points. A* optimizes the grid path, not the globally shortest continuous path.
- Replan nominally every 0.25 s while obstructed, or when the target changes by at least 16 px. Invalidated route may trigger next-tick replanning; no route yields zero desired velocity. No multi-agent global planning or crowd avoidance guarantee.
- Enemy attack start and melee impact, player melee/nova and loot selection require static line of sight. Ranged arrows still use physical ray collision; an arrow committed before a player moves retains its locked direction. Aggro can detect through obstacles, deliberately. All other actions and transaction rules unchanged.
- Wave 1: 4 slimes; wave 2: 2 slimes + skeleton + archer; wave 3+: slime + skeleton + archer + elite. Elite: 90 HP, 32 px/s, 145 px aggro, 27 px attack trigger, 36 XP. Standard: 16 damage, 30 px radius, 0.48 s warning, 1.15 s cooldown. Heavy: 24 damage, 46 px radius, 0.72 s warning, 1.55 s cooldown. Alternation advances on accepted warning, including interrupted warnings. Roll immunity and hit interruption retain existing semantics.
- New navigation code consumes no RNG. Spawn fallback uses a fixed candidate order if initial jittered spawn is invalid or too close to player/another spawn. Three existing RNG streams unchanged. Existing research labels remain unchanged; attack success follows actual applied damage. No research dataset or fault injection yet.

## Run
`& $Godot --headless --path D:\Shadowfall --editor --import`
Then run `smoke`, `skills_smoke`, `inventory_smoke`, `localization_smoke`, `shop_smoke`, `navigation_smoke` (tools/test.ps1 also runs them). Expected prior checks 62/42/54/12/45. New suite: 42 checks on full path, plus timing of 200 repeated fixed-corpus obstructed queries (35 distinct offset pairs). Timing is measured on local machine; not a claim of FPS or algorithm superiority. Require full summary and exit 0; no script/runtime errors.

## Manual acceptance
1. Launch; Chinese HUD and inventory/shop controls unchanged. Verify thicket/rock/ruin solid, player cannot walk/roll through them.
2. Lure a slime around a thicket; verify it follows a detour without teleporting. Change position and verify it updates pursuit. Multiple enemies may temporarily block one another.
3. Fire a bolt into an obstacle, and cast nova with a target across it; no through-wall damage. Confirm arrows stop at the same obstacles and archer will not start a shot without LOS.
4. Wave 1/2 composition unchanged. Reach wave 3, verify one elite and the alternation of normal and heavy warning rings; move or roll away, interrupt with a hit, kill it and verify XP/drop once.
5. Loot close to opposite side of obstacle cannot be collected through the wall. Pick up from accessible side. Equip/use/sell/buy/discard with unchanged prices and rules.
6. Die/restart: scene, obstacles, waves, gold/equipment reset. Confirm offline. Run all six tests, retain logs, screenshot wave 3 and a detour if possible.
7. Only after PASS, commit on feature/navigation-v0.1.6 and fast-forward master; tag v0.1.6.
