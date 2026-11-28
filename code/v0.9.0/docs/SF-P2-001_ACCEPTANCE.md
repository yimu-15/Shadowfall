# SF-P2-001 — v0.2.0 candidate
Base accepted v0.1.7 / a0b1018. No Godot execution in authoring environment.

- F5 starts in 灰烬镇; NPCs and physical town roofs visible; no monsters, no attack/cast/damage in town.
- E near merchant opens shop; near mentor opens skill panel; near rest restores HP/MP/stamina; near east portal enters forest. T/K and actual transactions require corresponding NPC in normal adventure. B/W/S/arrow/Enter/U/I/X still work. F near merchant only. Forest west portal returns town.
- Same player and inventory objects persist; stats, gear, skills, cooldowns, coins, wave/kills, forest enemies, loot and RNG preserved. Forest actors detached while town active. Wave timer frozen while town. In-flight projectiles and feedback cleared on region switch. R resets whole run to town. No disk save yet.
- Auto pickup within 26px, blocked by solid obstacles, sorted distance then drop ID. Full bag receives coins only, retains equipment; zero repeat credit. Discarded item rearmed only after leaving pickup radius; panel/death pauses pickup. E no longer picks up. No automatic equip.
- Legacy forest scene (F6) preserves old transaction seam and unrestricted shop for historical regression; normal F5 uses adventure scene. All seven earlier tests unchanged (304 checks). New adventure_smoke.gd has 51 check calls expected on full path. No claimed runtime pass until local Godot log.
- Check both portal transitions repeatedly, town roofs collision, no stale projectiles, no invisible enemies, auto pickup walking/rolling, full bag behavior, discard leave/return, NPC restrictions and Chinese footer. Test R from both regions and on death. No network/Python required.
