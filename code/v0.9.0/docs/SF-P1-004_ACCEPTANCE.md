# SF-P1-004 — v0.1.3 candidate

Baseline: accepted v0.1.2, local commit 12359c7. Requires Godot 4.7.2; no Python or network. Apply at project root. No prior tests modified.

## Rules
- Every enemy death creates one non-colliding loot bundle, 4–8 gold plus optional item. First three kills guarantee Rusted Blade, Leather Armor, Health Potion respectively. Later rolls: potion 25%, common weapon 17%, common armor 17%, rare weapon 8%, rare armor 8%, epic weapon 3%, epic armor 3%, gold-only 19%. Independent seed 1731. Gold is only credited on pickup.
- E picks nearest unclaimed drop within 26 world pixels, stable older ID on exact tie. 8 bag slots; each item occupies one slot; gold-only does not. Full bag rejects entire item bundle (including gold). No item expiry, discard or selling yet. Loot remains until picked up or run reset.
- B toggles live bag, no pause. Up/Down select, Enter equips gear or consumes selected potion, U removes weapon, I removes armor. H uses first potion outside bag. Inventory open blocks new movement/attack/roll/skill inputs, pending actions/knockback/enemies continue. Item operations require alive and READY; pickup also requires bag closed. R resets entire run.
- Weapons common/rare/epic add 3/6/10 to base attack; armor adds 2/4/6 defense. Damage received is max(1, raw-defense) capped at HP for positive raw damage. Normal, critical and both skills use effective attack. Weapon/armor replace by swap into selected slot, unequip needs an empty slot. Potion restores up to 35 HP, not consumed at full HP and cannot resurrect.

## Test
```powershell
$Godot = 'D:\Tools\Godot\Godot_v4.7.2-stable_win64_console.exe'
& $Godot --headless --path (Get-Location).Path --editor --import
& $Godot --headless --path (Get-Location).Path --script res://tests/smoke.gd
& $Godot --headless --path (Get-Location).Path --script res://tests/skills_smoke.gd
& $Godot --headless --path (Get-Location).Path --script res://tests/inventory_smoke.gd
```
Expected full-path counts 62/42/54, zero failures and exit codes zero, no Godot errors. Local execution required. Manual: first three drops; range, gold, duplicate pickup; gear swap/removal; stat changes; potion full/low HP; full bag rejection; live bag controls; death and reset; old combat and skills. Tests freeze actors and exercise methods; they do not prove input/rendering behavior.
