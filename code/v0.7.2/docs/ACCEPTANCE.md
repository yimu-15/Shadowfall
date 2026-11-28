# SF-P1-001 local acceptance

- [ ] Project opens in Godot 4.7.2 Stable, F5 runs without parser/runtime errors.
- [ ] WASD moves; diagonal input is normalized; player cannot cross arena boundary.
- [ ] Mouse aim and LMB (hold or click) show swing; cooldown limits attack; enemies behind/outside range take no damage.
- [ ] A slime begins chasing when near; contact attack lowers HP, temporary immunity prevents rapid damage; knockback works.
- [ ] Each isolated slime takes three initial attacks and dies once. XP +12; damage numbers and death particles appear.
- [ ] Three kills grant level 2, max HP 115 and ATK 15; HUD reflects change, HP restored.
- [ ] Fourth kill grants remaining XP (12) and next wave spawns after about 1.5 s, wave 2 shown.
- [ ] Let enemies kill player: game-over overlay appears, no player movement/attacks, R resets level, HP, kill count and wave.
- [ ] Headless smoke command exits 0 with SHADOWFALL_SMOKE: PASS failures=0.
- [ ] No Python process, server or internet required; normal play creates no research dataset.

Record exact Godot version, console output, gameplay screenshot, failed cases and reproduction steps. Do not mark tests PASS without running them.
