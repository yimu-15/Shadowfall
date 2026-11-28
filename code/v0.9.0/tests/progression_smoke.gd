extends SceneTree

const Forest = preload("res://scenes/forest.tscn")
const Catalog = preload("res://scripts/inventory/item_catalog.gd")
const Shop = preload("res://scripts/inventory/shop.gd")
const Zh = preload("res://scripts/ui/zh_cn.gd")
const Progress = preload("res://scripts/combat/skill_progress.gd")
const Inventory = preload("res://scripts/inventory/inventory.gd")
const Combat = preload("res://scripts/combat/combat.gd")
const Player = preload("res://scripts/player/player.gd")
const World = preload("res://scripts/world/forest.gd")
var failures := 0
var checks := 0
var observed: Array[Dictionary] = []
var truths: Array[Dictionary] = []

func _initialize() -> void:
	call_deferred("_run")

func check(ok: bool, description: String) -> void:
	checks += 1
	if ok:
		print("PASS: ", description)
	else:
		failures += 1
		printerr("FAIL: ", description)

func _run() -> void:
	check(Catalog.valid("sunforged_blade") and Catalog.kind("sunforged_blade") == "weapon" and Catalog.bonus("sunforged_blade") == 16, "legendary weapon")
	check(Catalog.valid("dawnplate") and Catalog.kind("dawnplate") == "armor" and Catalog.bonus("dawnplate") == 9, "legendary armor")
	check(Zh.item_name("sunforged_blade") == "曜日圣剑" and Zh.quality_name("legendary") == "传说", "legendary localization")
	check(Catalog.color("sunforged_blade") == Color("ffd36b") and Catalog.color("moonsteel_blade") != Catalog.color("shadowfang"), "distinct quality colors")
	var bag = Inventory.new()
	bag.gold = 140
	check(Shop.buy(bag, 7) and bag.gold == 0 and bag.slots[0] == "sunforged_blade", "legendary exact balance purchase")
	check(Shop.sell(bag, 0) and bag.gold == 70, "legendary resale")
	var progress = Progress.new()
	check(progress.can_cast(0) and progress.can_cast(1) and not progress.can_cast(2), "initial unlocks")
	check(not progress.can_cast(-1) and not progress.can_cast(3), "invalid skill slots")
	check(not progress.purchase(0, bag) and bag.gold == 70, "insufficient unlock balance")
	check(not progress.purchase(5, bag) and bag.gold == 70, "locked skill upgrade rejected")
	bag.gold = 80
	check(progress.purchase(0, bag) and progress.can_cast(2) and bag.gold == 0, "unlock commits exact debit")
	check(not progress.purchase(0, bag), "cannot unlock twice")
	bag.gold = 150
	check(progress.purchase(1, bag) and progress.power(0, 12) == 22 and bag.gold == 120, "first damage rank changes power")
	check(progress.purchase(1, bag) and bag.gold == 70, "second rank costs fifty")
	check(progress.purchase(1, bag) and bag.gold == 0 and progress.damage_rank[0] == 3, "third rank costs seventy")
	bag.gold = 100
	check(not progress.purchase(1, bag) and bag.gold == 100, "rank cap atomic rejection")
	check(progress.purchase(2, bag) and is_equal_approx(progress.reach(0), 55.2), "range upgrade changes nova radius")
	check(progress.damage_rank[1] == 0 and progress.range_rank[1] == 0, "skill upgrades independent")
	var snap: Dictionary = progress.snapshot()
	progress.damage_rank[1] = 2
	check(snap["skill_damage_rank"][1] == 0, "skill snapshot not aliased")
	var world = Forest.instantiate()
	root.add_child(world)
	world.smoke_mode = true
	world.set_physics_process(false)
	var player = world.player
	player.set_physics_process(false)
	var enemies := get_nodes_in_group(&"enemies")
	for enemy in enemies:
		enemy.set_physics_process(false)
		enemy.global_position = Vector2(390, 90)
	player.global_position = Vector2(240, 149)
	var first = enemies[0]
	var second = enemies[1]
	first.global_position = Vector2(293, 149)
	second.global_position = Vector2(270, 149)
	check(first.hp == 30 and first.base_hp == 30, "wave one base HP")
	check(not player.try_skill(2, Vector2.RIGHT) and player.stats.mp == 60.0, "locked cast rejected before debit")
	world.inventory.gold = 500
	world.gateway.observation_event.connect(func(r: Dictionary): observed.append(r))
	world.gateway.truth_record.connect(func(r: Dictionary): truths.append(r))
	world.gateway.enabled = true
	check(not world.try_skill_purchase(0) and world.inventory.gold == 500, "closed panel rejects upgrade")
	world.player.inventory_open = true
	world.panel = World.PanelMode.SKILLS
	check(world.try_skill_purchase(0) and player.progress.can_cast(2) and world.inventory.gold == 420, "world unlock")
	check(observed.back()["payload"] == {"row": 0} and truths.back()["state"]["gold_delta"] == -80 and truths.back()["true_outcome"], "upgrade public request and private truth")
	check(world.try_skill_purchase(1) and world.try_skill_purchase(2), "world damage and radius upgrade")
	check(world.try_skill_purchase(4) and is_equal_approx(player.progress.reach(1), 276.0), "bolt range upgrade purchased")
	world.player.inventory_open = false
	check(player.try_skill(0, Vector2.RIGHT) and first.hp == 8 and second.hp == 8, "upgraded nova actually hits extended range for upgraded damage")
	check(is_equal_approx(player.flash_radius, 55.2), "nova rendered radius tracks actual range")
	player.advance_action(3.0)
	# Restore targets for controlled hit effects; no XP or RNG manipulation.
	first.hp = 30
	second.hp = 30
	first.global_position = Vector2(270, 149)
	second.global_position = Vector2(390, 90)
	check(Combat.strike(self, player.global_position, Vector2.RIGHT, 1, false, "moonsteel_blade") == 1 and first.slow_timer == 1.5, "blue weapon applies actual slow")
	first.slow_timer = 0.0
	check(Combat.strike(self, player.global_position, Vector2.RIGHT, 1, false, "shadowfang") == 1 and is_equal_approx(first.knockback.length(), 125.0) and first.slow_timer == 0.0, "purple weapon applies stronger knockback")
	check(Combat.strike(self, player.global_position, Vector2.RIGHT, 1, false, "sunforged_blade") == 1 and first.slow_timer == 1.5 and is_equal_approx(first.knockback.length(), 125.0), "gold weapon combines both effects")
	check(world.feedback.gear_hits.back()["quality"] == "legendary", "actual hit produces gold effect record")
	check(world.inventory.accept_loot("sunforged_blade", 0) and world.try_equip(0) and player.weapon_id == "sunforged_blade" and player.stats.effective_damage() == 28, "world equips legendary weapon")
	check(world.inventory.accept_loot("dawnplate", 0) and world.try_equip(0) and player.armor_id == "dawnplate" and player.stats.defense == 9, "world equips legendary armor")
	check(world.try_unequip("weapon") and player.weapon_id == "" and player.stats.effective_damage() == 12, "unequip resets weapon effect")
	check(world.try_equip(0), "re-equip gold weapon")
	# Projectile retains launch profile after gear is removed.
	first.global_position = Vector2(390, 90)
	player.stats.mp = 60.0
	check(player.try_skill(1, Vector2.RIGHT), "gold bolt cast")
	var bolts := get_nodes_in_group(&"projectiles")
	check(bolts.size() == 1, "one gold bolt")
	if bolts.size() == 1:
		var bolt = bolts[0]
		bolt.set_physics_process(false)
		player.advance_action(1.0)
		check(world.try_unequip("weapon") and bolt.weapon_id == "sunforged_blade" and bolt.damage == 49 and is_equal_approx(bolt.lifetime, 1.15), "projectile snapshots weapon and damage")
		second.hp = 60
		check(bolt.resolve_collision(second) and second.hp == 11 and second.slow_timer == 1.5 and is_equal_approx(second.knockback.length(), 125.0), "projectile retains on-hit effects after unequip")
	else:
		player.advance_action(1.0)
		check(false, "projectile snapshots weapon and damage")
		check(false, "projectile retains on-hit effects after unequip")
	first.global_position = Vector2(300, 149)
	first.hp = 30
	player.stats.mp = 60.0
	check(player.try_skill(2, Vector2.RIGHT) and first.hp == 4 and player.stats.mp == 36.0 and player.flash_slot == 2, "unlocked thunder skill actual damage and MP")
	player.advance_action(4.0)
	world.player.inventory_open = true
	world.panel = World.PanelMode.SKILLS
	world.move_panel_selection(-1)
	check(world.skill_row == 6, "skill panel wraps independently")
	var before: int = world.inventory.gold
	player.action = Player.Action.RECOVERY
	check(not world.try_skill_purchase(3) and world.inventory.gold == before, "busy state rejects upgrade")
	player.action = Player.Action.READY
	world.player.inventory_open = false
	# Actual later-wave spawn and per-type base scaling.
	for enemy in enemies:
		if is_instance_valid(enemy) and not enemy.is_queued_for_deletion():
			enemy.receive_hit(999, player.global_position)
	world._physics_process(2.0)
	var count := 0
	var scaled := true
	for enemy in get_nodes_in_group(&"enemies"):
		if not enemy.is_queued_for_deletion():
			enemy.set_physics_process(false)
			count += 1
			scaled = scaled and enemy.hp == roundi(enemy.base_hp * 1.15) and enemy.hp > enemy.base_hp
	check(world.wave == 2 and count == 4 and scaled, "all wave two spawns scaled")
	for enemy in get_nodes_in_group(&"enemies"):
		if not enemy.is_queued_for_deletion():
			var previous: int = enemy.hp
			enemy.scale_for_wave(3)
			scaled = scaled and enemy.hp == roundi(enemy.base_hp * 1.30) and enemy.hp > previous
	check(scaled, "third wave scaling uses original base not previous max")
	check(world.state_snapshot().has("skill_range_rank"), "truth includes skill growth")
	var paired := observed.size() == truths.size()
	for i in range(mini(observed.size(), truths.size())):
		paired = paired and observed[i]["action_id"] == truths[i]["action_id"] and not observed[i].has("state") and not observed[i].has("true_outcome")
	check(paired, "all progression requests have separate paired truth")
	world.queue_free()
	await process_frame
	print("SHADOWFALL_PROGRESSION: ", "PASS" if failures == 0 else "FAIL", " failures=", failures, " checks=", checks)
	quit(0 if failures == 0 else 1)
