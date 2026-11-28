# SF-P1-008 — v0.1.7 candidate
Baseline: accepted v0.1.6 (7c7758a). No runtime execution in authoring environment.

## Rules
- White/common: existing bonuses, white slash and impact particles. Blue Moonsteel: 35% movement slow for 1.5 s; refresh, no stacking. Purple Shadowfang: knockback initial speed 125 vs 65 px/s. Gold Sunforged: both effects, ATK +16. Effects are applied once per successful nonlethal hit; impact visuals also on lethal hits. Slow affects chase only, not warning/cooldown or knockback. All collision and LOS gates remain.
- Armor: +2/4/6/9 defense; appearance and hit ring follow quality. Positive damage floor remains 1. Gold armor dawnplate. Legendary items 140 buy/70 sell. First three guaranteed drops unchanged; after that each legendary has 1% probability. Existing random categories unchanged, gold-only probability 17%. Gold bundle increases by wave-1.
- K skill panel, W/S or arrows, Enter; B/K close. 3 selects thunder only after unlock (80 gold). No inventory slots consumed. Damage and range ranks per skill 0..3; prices 30/50/70 for each track. Damage +20% base multiplier per rank; reach +15% base per rank. Thunder radial base radius 68, multiplier 2.2, MP 24, cooldown 3.5s. Nova and Bolt retain base stats. Bolt captures gear, damage and lifetime at launch. All new state resets on R.
- Wave HP = round(base_hp * (1 + .15*(wave-1))). Applied once when spawning, no retroactive damage changes. Attack damage, XP, counts and types unchanged.
- Previous test counts remain 257; intentionally change only shop stock/wrap, locked slot wording, skeleton/archer second-wave HP and elite third-wave HP expectations. Other old checks unchanged. New progression suite expects 47 checks (two alternative check pairs execute once each).

## Manual checks
1. All four qualities render distinct weapon, armor, slash, hit and skill colors/shapes; gold loot ring and spikes visible. No wall bypass, no extra hits from particles.
2. Blue slows, purple knocks back, gold combines; remove weapon to restore default. Gold armor reduces damage; verify minimum damage 1.
3. Shop scrolls to 8th/9th item; buy/sell correct; B/T/K transitions, W/S and arrows retain behavior. Reject busy/dead/insufficient funds.
4. Unlock thunder for 80 gold; cannot use before purchase; 3 selects and RMB casts after unlock. Independent upgrades, rank cap, actual range and damage match HUD. Skill range cannot bypass walls.
5. Wave 2 slime 35, skeleton 55, archer 28; wave 3 slime 39, skeleton 62, archer 31, elite 117. Base HP preserved; next waves keep growing. R resets gear, gold, ranks and unlocks.
6. Run all seven test scripts and inspect errors, PASS totals and real NAV_BENCH. Capture actual screenshots if layout issues. Do not claim acceptance until local tests pass.
