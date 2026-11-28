# SF-P2-003 / v0.2.2 candidate
Base: accepted v0.2.1, commit 58dd902. No Godot runtime available in authoring container. Local acceptance required before tagging.

## Manual checks
1. F5 starts in safe town; enter large forest normally. East gate (920,270) is sealed until two **distinct** forest camps are cleared; then E enters dungeon. Repeated clears of one camp do not unlock it.
2. Dungeon uses stone floor, three rooms, camera and independent M map. First room activates four enemies when within 150 px. Closed gates stop bodies, projectiles and line-of-sight attacks. Clear a room; only its next gate disappears. Check A* navigation through the opened passage.
3. First two rooms rank 4/5 (one each slime/skeleton/archer/elite); final rank 6 (two elites, skeleton and archer). No respawn. One chest per cleared room: guard armor+30, shadowfang+50, sunforged blade+80 gold. E opens; automatic collector receives; full bag retains item and collects gold. No duplicate rewards.
4. Return at west dungeon portal, then town. Return again; same enemy HP, cleared gates, loot and chest progress. Forest timers freeze during dungeon; town NPC access remains gated. No projectiles cross regions. R resets all; no disk save.
5. Final seal opens after all three rooms. E displays preview only, no boss fight/reward.
6. Verify all former checks and new tests; no script errors. Preserve full logs.

## Automated checks
smoke 62, skills_smoke 42, inventory_smoke 54, localization_smoke 12, shop_smoke 45, navigation_smoke 42, progression_smoke 47, adventure_smoke 51, exploration_smoke 47, dungeon_smoke 62. Expected total 464, failures=0. Old nine scripts unchanged byte-for-byte. `dungeon_smoke` includes actual CharacterBody2D movement against closed/open gate, real enemy receive_hit and pickup transaction, and region state restoration. Static Python check of AStar grid geometry: 3 components/5754 free centers closed; 2/5798 after gate 1; 1/5842 after gate 2. These are not runtime test results.
