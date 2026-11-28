# SF-P1-003 / v0.1.2 candidate
Apply over accepted v0.1.1 (61ef372). Godot 4.7.2 Standard. No Python required. Preserve existing .uid files and commit newly generated ones. This patch does not contain .git or project.godot.

## Rules
- Wave 1: 4 slimes; wave 2 onward: 2 slimes, 1 skeleton, 1 archer. XP 12/20/16. Enemy base preserves original slime parameters and public interfaces. Skeleton HP48, 14 damage, 0.44 s warning, 23 trigger / 29 impact range, 36 speed, 1.10 s cooldown. Archer HP24, 10 damage, 0.50 s warning, 116 trigger range, 34 speed, 1.45 s cooldown, locked aim; 155 px/s arrow, 2 s life. No retreat, pathfinding or friendly fire.
- Player max MP60, passive 5/s; no instant MP refill on level-up. 1 Frost Nova, 2 Arc Bolt, RMB casts once on press. Nova costs 18 MP, cooldown 2.4 s, radius48, damage round(ATK*1.5); no slow effect yet. Bolt costs 12 MP, cooldown 1.2 s, speed240, life1 s, damage round(ATK*1.75). Both require READY; 0.30 s recovery, no crit. Nova can hit several enemies, bolt hits first wall or opposing body only; invulnerability consumes projectile without damage. Projectiles ray-test center trajectory, not swept sprite radius. No internal obstacles yet.
- Skill result labels commit, not damage; ordinary attacks and rolls retain old meaning. Research mode default off, no files emitted.

## Automated
Run both suites with console Godot, capture logs and exit codes:
`--headless --path D:\Shadowfall --editor --import`
`--headless --path D:\Shadowfall --script res://tests/smoke.gd`
`--headless --path D:\Shadowfall --script res://tests/skills_smoke.gd`
Both should report PASS, failures=0, exit code 0, without script errors. Legacy 62 checks are unchanged. New suite tests MP, skills, actual physics ray, wave composition, enemy warning, locked aim, immunity, and event isolation. Authoring environment did not execute Godot.

## Manual
1. Import and F5, no script errors. Initial HP100 STA100 MP60, LV1 ATK12. Existing input and attack/roll remain intact.
2. Kill four slimes; wave2 includes 2 slimes, skeleton, archer; XP rewards correct.
3. Skeleton warning then damage; interrupt or dodge as before. Archer purple warning line, arrow travels in locked direction; sidestep/roll avoids damage. Arrow does not hit allies. Projectiles stop at wall.
4. 1/2 changes skill highlight; RMB casts. Nova hits nearby enemies in all directions (no slowing); bolt moves toward cursor, can miss, hits at most one enemy. Check MP debits and independent cooldowns; low MP blocks cast. MP regenerates, caps at60.
5. Attack/roll/skill are mutually exclusive during recovery. Death clears projectiles and restart resets MP/skills/waves. No AI dependencies.
6. Verify HUD at 960x540 and damage feedback; run both tests, save logs. Do not tag until accepted.
