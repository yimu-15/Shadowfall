# SF-P2-002 v0.2.1 acceptance
Baseline: accepted v0.2.0 / 93619ab. Old eight tests unchanged (355 checks); new exploration_smoke.gd has 47 checks. Run Godot import and all nine scripts with full PASS summaries, zero errors and exit 0. Candidate not run in authoring environment.

Manual checks:
- F5 starts town; safe zone, NPCs, equipment/shop/skills still function.
- E at gate enters expanded forest, camera follows/clamps and returns to fixed town view.
- HUD stays in screen space; M toggles minimap, unexplored cells dark, discovered camps shown, percent monotone during run.
- Four camps activate near player, do not spawn duplicate enemies while active; enemies navigate walls and remain physically collidable. Clear count increases, local rank increases on respawn; no global wave spawn.
- Clear a camp, open chest with E, collect via proximity; re-opening never duplicates. Full bag still collects gold. Leave/re-enter after 18s and >180px rearm: new group, chest stays open.
- Forest timers/enemy HP/loot/exploration remain when visiting town, R resets all. All eight legacy regression suites and new suite pass.

Limitations: no dungeon, save, quests, enemy leash, or asset pack; camp simulation continues across the active forest even off-screen; camp timers freeze in town. Static grid connectivity is not a runtime performance result.
