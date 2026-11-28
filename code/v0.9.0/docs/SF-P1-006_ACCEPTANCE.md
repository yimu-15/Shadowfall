# SF-P1-006 — v0.1.5 acceptance (candidate)
Base: v0.1.4 / local reported 3f65f38. No Godot runtime available during patch authoring.

## Controls and manual checks
- B opens bag; W/S and Up/Down navigate (wrap 8 slots); while open no new player movement/combat. Closing restores W/S movement.
- Enter equips or uses selected item; U/I unequip, X drops selected bag item, F sells selected bag item at displayed price. Equipped items must first be unequipped; full bag still blocks unequip.
- T opens temporary merchant (BUY); Tab switches BUY/SELL. Selection wraps 7 rows in BUY and 8 slots in SELL. Enter executes only current tab's transaction. T returns to bag, B closes. F sells in SELL or bag, not BUY.
- Prices: potion 10/5, common weapon and armor 16/8, rare weapon and armor 36/18, epic weapon and armor 70/35 (buy/sell). Infinite stock, no profit on buy-resell. No persistent saves.
- Insufficient gold, full bag, invalid slot, busy or dead state: no partial commit. Successful sale frees a slot; dropped items are recoverable and contain no gold. Repeated requests on an empty slot fail. Death closes the panel. R resets gold, equipment, inventory and shop selection.
- Chinese messages and price details fit the 480x270 viewport, including at high gold values; check real rendering manually. Combat continues while any panel is open.
- Existing attack, dodge, skills, equipment and loot behavior unchanged.

## Automated suites
Run `tools/test.ps1 -Godot <path>` or all five scripts individually after import. Expected existing checks: smoke 62, skills 42, inventory 54, localization 12. New shop smoke validates bindings, price table, transactions, world integration, independent selection, drop recovery, failure paths, public/private event separation and representative font/width checks. Tests freeze physics for deterministic state checks; actual input, render and real-time behavior need manual validation.

Require expected PASS summary and exit code 0 from each suite, with no script errors. Commit/tag only after actual local acceptance. A* and elite enemies are deferred to the next round to isolate transaction regressions.
