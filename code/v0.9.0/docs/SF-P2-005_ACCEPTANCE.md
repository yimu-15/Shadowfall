# SF-P2-005 v0.2.4 acceptance
Baseline: accepted v0.2.3 (`ededb0a`). New normal main scene `arsenal_adventure.tscn`. Historical scene fixtures and eleven original test scripts retained. This is a candidate patch; Godot runtime acceptance must be performed locally.

## Controls and manual acceptance
- Start game from town, verify 12 bag slots scroll and shop has 12 products; existing nine rows remain in original order. All original quest/forest/dungeon mechanics continue.
- Buy/equip frost iron greatsword (48 gold), ember staff (90), dusk twin blades (155). Check attack speed, reach and arc, actual damage and control effects, weapon shapes, skill tint, comparison details, and sale prices. Greatsword = wide slow swing; staff = ranged narrow cone, closest visible enemy only; twins = rapid short-range single strike per swing, not double damage.
- Collect six potions; 5+1 stacks. Use H/Enter, sell F/Enter near merchant, drop X from bag: one potion per action. Fill bag; potions may enter a nonfull stack, coins collected independently even when all stacks full. Discard is blocked until leaving pickup radius.
- At mentor unlock skills 4/5/6 (100/120/130 gold). K panel scrolls 16 rows. Independently upgrade damage/range, three ranks max. Number keys select unlocked skills, right mouse casts. Fire radius 82; drain radius 54 heals 25% actual damage rounded down per enemy; sword wave range 310, single-hit swept ray, no wall penetration. All original skills and costs retained. Observe six skill indicators.
- Return to town and dungeon; state persists, R restarts and clears progression. No network, Python or extra dependencies.

## Automated
`powershell -ExecutionPolicy Bypass -File .\tools\test.ps1 -Godot 'D:\Tools\Godot\Godot_v4.7.2-stable_win64_console.exe'`
Expected: all 11 earlier suites 528 checks plus `SHADOWFALL_ARSENAL: PASS failures=0 checks=64`, total 592 checks. Script requires exact suite summary, exit 0, no script errors and saves logs in `build/logs`. The new suite exercises actual attack timings, damage, projectile ray, stacking and transaction semantics. Do not report expected results as measured.
