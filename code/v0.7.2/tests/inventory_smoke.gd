extends SceneTree

const Forest = preload("res://scenes/forest.tscn")
const Inventory = preload("res://scripts/inventory/inventory.gd")
const Catalog = preload("res://scripts/inventory/item_catalog.gd")
const Stats = preload("res://scripts/core/player_stats.gd")
const Player = preload("res://scripts/player/player.gd")
var failures := 0
var checks := 0
var observed: Array[Dictionary] = []
var truths: Array[Dictionary] = []

func _initialize() -> void:
	call_deferred("_run")

func check(condition: bool, description: String) -> void:
	checks += 1
	if condition:
		print("PASS: ", description)
	else:
		failures += 1
		printerr("FAIL: ", description)

func _run() -> void:
	var bag = Inventory.new()
	var stats = Stats.new()
	check(bag.slots.size() == 8 and bag.first_empty() == 0 and bag.gold == 0, "initial inventory")
	check(not bag.accept_loot("unknown", 10) and bag.gold == 0, "unknown item rejects gold too")
	check(not bag.accept_loot("", -5) and not bag.accept_loot("", 0), "invalid loot rejected")
	check(bag.accept_loot("rusted_blade", 5) and bag.gold == 5 and bag.slots[0] == "rusted_blade", "combined loot commit")
	check(bag.equip(0) and bag.weapon == "rusted_blade" and bag.slots[0] == "", "equip removes from bag")
	check(bag.accept_loot("moonsteel_blade", 0) and bag.equip(0) and bag.weapon == "moonsteel_blade" and bag.slots[0] == "rusted_blade", "replacement swaps old weapon into same slot")
	check(not bag.equip(-1) and not bag.equip(8), "invalid slots rejected")
	check(bag.unequip("weapon") and bag.weapon == "" and bag.slots[1] == "moonsteel_blade", "unequip returns item")
	check(not bag.unequip("weapon") and not bag.unequip("unknown"), "empty and invalid equipment rejected")
	check(bag.accept_loot("health_potion", 0) and bag.potion_count() == 1, "potion added")
	check(not bag.equip(bag.potion_slot()), "potion cannot be equipped")
	check(not bag.use_potion(bag.potion_slot(), stats) and bag.potion_count() == 1, "full HP preserves potion")
	stats.hp = 90
	check(bag.use_potion(bag.potion_slot(), stats) and stats.hp == 100 and bag.potion_count() == 0, "potion heals to cap and consumes once")
	check(bag.accept_loot("health_potion", 0), "second potion added")
	stats.hp = 20
	check(bag.use_potion(bag.potion_slot(), stats) and stats.hp == 55, "potion heals exactly 35 when room")
	check(bag.accept_loot("leather_armor", 0) and bag.equip(2), "armor equip")
	while bag.first_empty() != -1:
		bag.accept_loot("health_potion", 0)
	var before: Dictionary = bag.snapshot()
	check(not bag.accept_loot("shadowfang", 8) and bag.snapshot() == before, "full bag rejects entire bundle")
	check(not bag.unequip("armor") and bag.armor == "leather_armor", "full bag preserves equipped armor")
	check(bag.accept_loot("", 8) and bag.gold == 13, "gold-only pickup works with full bag")
	stats.hp = 0
	check(not bag.use_potion(bag.potion_slot(), stats) and stats.hp == 0, "potion cannot resurrect")
	var rng_a := RandomNumberGenerator.new()
	var rng_b := RandomNumberGenerator.new()
	rng_a.seed = 1731
	rng_b.seed = 1731
	var matching := true
	for i in range(1, 31):
		if Catalog.roll_drop(i, rng_a) != Catalog.roll_drop(i, rng_b):
			matching = false
	check(matching, "isolated loot RNG sequence reproducible")
	var world = Forest.instantiate()
	root.add_child(world)
	world.smoke_mode = true
	world.set_physics_process(false)
	var player = world.player
	player.set_physics_process(false)
	player.global_position = Vector2(240, 149)
	var enemies := get_nodes_in_group(&"enemies")
	check(enemies.size() == 4, "initial wave unchanged")
	if enemies.size() != 4:
		_finish(world)
		return
	for enemy in enemies:
		enemy.set_physics_process(false)
		enemy.global_position = Vector2(390, 90)
	var first = enemies[0]
	first.global_position = player.global_position + Vector2(20, 0)
	var combat_state: int = player.combat_rng.state
	var world_state: int = world.rng.state
	first.receive_hit(999, player.global_position)
	check(world.kills == 1 and player.stats.exp == 12 and world.loot_root.get_child_count() == 1, "kill spawns one loot bundle and XP")
	check(player.combat_rng.state == combat_state and world.rng.state == world_state, "drop RNG leaves combat and world RNG unchanged")
	var drop = world.loot_root.get_child(0)
	check(drop.item_id == "rusted_blade" and drop.gold >= 4 and drop.gold <= 8, "first drop guaranteed weapon and gold")
	check(world.inventory.gold == 0, "gold not awarded before pickup")
	world.gateway.observation_event.connect(func(record: Dictionary): observed.append(record))
	world.gateway.truth_record.connect(func(record: Dictionary): truths.append(record))
	player.global_position = Vector2(100, 100)
	world.gateway.enabled = true
	check(not world.try_pickup() and world.inventory.gold == 0 and not drop.claimed, "out of range pickup rejected")
	player.global_position = Vector2(240, 149)
	check(world.try_pickup() and drop.claimed and world.inventory.gold == drop.gold, "nearby loot collected")
	check(not drop.claim(world.inventory) and world.inventory.gold == drop.gold, "claimed loot cannot be collected twice")
	check(observed.size() == 2 and truths.size() == 2, "success and rejection both recorded")
	if observed.size() == 2 and truths.size() == 2:
		check(not truths[0]["true_outcome"] and truths[1]["true_outcome"] and observed[1]["action_id"] == truths[1]["action_id"], "pickup labels and IDs paired")
		check(observed[1]["payload"].is_empty() and not observed[1].has("state") and not observed[1].has("true_outcome"), "pickup public request excludes hidden state")
		check(truths[1]["state"]["inventory_items"][0] == "rusted_blade" and truths[1]["state"]["gold"] == drop.gold, "truth includes committed inventory and gold")
	check(world.try_equip(0) and player.stats.damage == 12 and player.stats.effective_damage() == 15, "weapon increases effective attack only")
	check(truths[1]["state"]["inventory_items"][0] == "rusted_blade", "record snapshot does not alias mutable inventory")
	var target = enemies[1]
	target.global_position = player.global_position + Vector2(25, 0)
	player.crit_chance = 0.0
	check(player.try_attack(Vector2.RIGHT), "equipped attack begins")
	check(not world.try_unequip("weapon") and player.stats.effective_damage() == 15, "equipment mutation rejected while attacking")
	player.advance_action(Player.WINDUP)
	check(target.hp == 15, "ordinary attack uses weapon bonus")
	player.advance_action(Player.RECOVERY)
	check(world.try_unequip("weapon") and player.stats.effective_damage() == 12, "unequip restores base attack")
	check(world.try_equip(0), "weapon re-equipped")
	target.global_position = Vector2(390, 90)
	var other = enemies[2]
	other.global_position = player.global_position + Vector2(25, 0)
	check(player.try_skill(0, Vector2.RIGHT) and other.hp == 7, "nova uses effective weapon damage")
	player.advance_action(0.31)
	check(world.inventory.accept_loot("leather_armor", 0) and world.try_equip(0) and player.stats.defense == 2, "armor updates actual defense")
	player.immune_timer = 0.0
	var hp_before: int = player.stats.hp
	check(player.receive_hit(8, Vector2.ZERO) and player.stats.hp == hp_before - 6, "armor reduces actual incoming damage")
	check(world.inventory.accept_loot("health_potion", 0) and world.try_potion(-1, true) and player.stats.hp == hp_before, "quick potion commits HP and consumes item")
	check(not world.try_potion(-1, true), "empty potion belt rejected")
	check(world.try_unequip("armor") and player.stats.defense == 0, "armor removal clears defense")
	player.stats.grant_exp(36)
	check(player.stats.level == 2 and player.stats.damage == 15 and player.stats.effective_damage() == 18, "level progression independent of equipment")
	# Two same-distance drops: oldest ID wins. Full bag keeps bundle intact.
	var older = world.spawn_loot(player.global_position + Vector2(10, 0), "shadowfang", 3)
	var newer = world.spawn_loot(player.global_position + Vector2(-10, 0), "", 4)
	check(world.nearest_loot() == older, "pickup tie uses stable older drop ID")
	while world.inventory.first_empty() != -1:
		world.inventory.accept_loot("health_potion", 0)
	var gold_before: int = world.inventory.gold
	check(not world.try_pickup() and not older.claimed and world.inventory.gold == gold_before, "world full bag preserves ground bundle")
	player.stats.hp = 50
	check(world.try_potion(-1, true) and world.try_pickup() and older.claimed, "free slot permits previously rejected pickup")
	check(world.try_pickup() and newer.claimed, "gold-only pickup succeeds with full bag")
	player.inventory_open = true
	check(not world.try_pickup(), "pickup disabled with bag open")
	player.immune_timer = 0.0
	player.receive_hit(999, Vector2.ZERO)
	check(world.ended and not player.inventory_open and not world.try_potion(-1, true) and not world.try_equip(0), "death closes bag and prevents item operations")
	var public_ids: Array[int] = []
	var truth_ids: Array[int] = []
	for record in observed:
		public_ids.append(int(record["action_id"]))
	for record in truths:
		truth_ids.append(int(record["action_id"]))
	public_ids.sort()
	truth_ids.sort()
	var all_paired := public_ids == truth_ids and public_ids.size() == observed.size()
	check(all_paired, "all emitted test requests have paired truth records")
	_finish(world)

func _finish(world) -> void:
	world.queue_free()
	print("SHADOWFALL_INVENTORY: ", "PASS" if failures == 0 else "FAIL", " failures=", failures, " checks=", checks)
	quit(0 if failures == 0 else 1)
