extends SceneTree

const WorldScript = preload("res://scripts/world/forest.gd")
const Zh = preload("res://scripts/ui/zh_cn.gd")
const Adventure = preload("res://scenes/adventure.tscn")
const InputSetup = preload("res://scripts/core/input_setup.gd")
const Projectile = preload("res://scripts/combat/projectile.gd")
var checks := 0
var failures := 0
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
	InputSetup.install()
	var has_e := false
	for event in InputMap.action_get_events(&"interact"):
		if event is InputEventKey and event.physical_keycode == KEY_E:
			has_e = true
	check(has_e and not InputMap.has_action(&"pickup"), "E is interaction not pickup")
	var footer := "WASD移动 左/右键战斗 空格翻滚 E交互 B背包 T商店 K强化 H药水 R重开"
	check(Zh.FONT.get_string_size(footer, HORIZONTAL_ALIGNMENT_LEFT, -1, Zh.fit_size(footer, 9, 468)).x <= 468, "adventure footer fits")
	var world = Adventure.instantiate()
	root.add_child(world)
	world.set_physics_process(false)
	var player = world.player
	player.set_physics_process(false)
	check(world.adventure_mode and world.in_town and player.safe_zone, "adventure starts in safe town")
	check(get_nodes_in_group(&"enemies").is_empty() and world.parked_enemies.size() == 4, "forest actors detached while in town")
	check(world.parked_obstacles.size() == 3 and world.get_node("Walls").get_child_count() == 4, "forest obstacles detached in town")
	check(not world.gateway.enabled and world.inventory.gold == 0, "new run starts clean and private")
	check(not player.try_attack(Vector2.RIGHT) and not player.try_skill(0, Vector2.RIGHT) and not player.receive_hit(8, Vector2.ZERO), "town prevents combat and damage")
	check(not world.try_interact(), "remote interaction rejected")
	check(not world.merchant_available() and not world.mentor_available(), "NPC proximity required")
	world.inventory.gold = 200
	player.inventory_open = true
	world.panel = WorldScript.PanelMode.BUY
	check(not world.try_buy(1) and world.inventory.gold == 200, "remote purchase rejected")
	player.inventory_open = false
	player.global_position = WorldScript.MERCHANT
	check(world.try_interact() and player.inventory_open and world.panel == WorldScript.PanelMode.BUY, "merchant E opens buying panel")
	check(world.try_buy(1) and world.inventory.gold == 184, "town purchase commits")
	world.panel = WorldScript.PanelMode.BAG
	check(world.try_equip(0) and player.stats.effective_damage() == 15, "town equipment affects stats")
	check(not world.try_interact(), "open panel blocks region interaction")
	player.inventory_open = false
	player.global_position = WorldScript.MENTOR
	check(world.try_interact() and world.panel == WorldScript.PanelMode.SKILLS, "mentor E opens skill panel")
	check(world.try_skill_purchase(0) and player.progress.can_cast(2) and world.inventory.gold == 104, "mentor unlock persists")
	check(world.try_skill_purchase(1) and player.progress.damage_rank[0] == 1 and world.inventory.gold == 74, "mentor upgrades skill")
	player.inventory_open = false
	player.global_position = WorldScript.REST
	player.stats.hp = 45
	player.stats.mp = 12.0
	player.stats.stamina = 10.0
	check(world.try_interact() and player.stats.hp == 100 and player.stats.mp == 60 and player.stats.stamina == 100, "rest restores three resources")
	check(not world.try_interact(), "full rest makes no state change")
	var town_drop = world.spawn_loot(Vector2(240, 205), "health_potion", 0)
	var state_before: Dictionary = world.state_snapshot()
	var old_enemy = world.parked_enemies[0]
	old_enemy.hp = 17
	var old_position: Vector2 = old_enemy.position
	var world_rng: int = world.rng.state
	var loot_rng: int = world.loot_rng.state
	var combat_rng: int = player.combat_rng.state
	world.gateway.enabled = true
	world.gateway.observation_event.connect(func(record: Dictionary): observed.append(record))
	world.gateway.truth_record.connect(func(record: Dictionary): truths.append(record))
	player.global_position = WorldScript.TOWN_GATE
	check(world.try_interact() and not world.in_town and not player.safe_zone, "gate enters forest")
	world.set_physics_process(false)
	for enemy in get_nodes_in_group(&"enemies"):
		enemy.set_physics_process(false)
	check(get_nodes_in_group(&"enemies").size() == 4 and old_enemy.hp == 17 and old_enemy.position == old_position, "same forest actors restored")
	check(world.get_node("Walls").get_child_count() == 7, "forest obstacles restored")
	var state_after: Dictionary = world.state_snapshot()
	state_after["region_id"] = state_before["region_id"]
	check(state_after == state_before and world.player == player, "player and progression preserved across travel")
	check(world.rng.state == world_rng and world.loot_rng.state == loot_rng and player.combat_rng.state == combat_rng, "travel consumes no gameplay RNG")
	check(observed.size() == 1 and truths.size() == 1 and observed[0]["payload"] == {"destination": "forest"} and truths[0]["state"]["region_id"] == "forest", "travel public destination and private region paired")
	check(not world.merchant_available() and not world.mentor_available() and world.loot_root != town_drop.get_parent(), "forest NPC access blocked and town loot isolated")
	player.global_position = Vector2(240, 149)
	var outside = world.spawn_loot(Vector2(270, 149), "", 8)
	check(world.collect_nearby_loot() == 0 and not outside.claimed, "outside radius not collected")
	player.global_position = Vector2(244, 149)
	var gold_before: int = world.inventory.gold
	# Exercise the same automatic path used by the real physics loop, not E.
	world.set_physics_process(true)
	await physics_frame
	await physics_frame
	world.set_physics_process(false)
	check(world.inventory.gold == gold_before + 8, "physics loop automatically collects at radius")
	check(world.collect_nearby_loot() == 0 and world.inventory.gold == gold_before + 8, "claimed gold cannot duplicate")
	player.global_position = Vector2(240, 149)
	var first = world.spawn_loot(Vector2(245, 149), "rusted_blade", 3)
	var second = world.spawn_loot(Vector2(235, 149), "leather_armor", 4)
	check(world.collect_nearby_loot() == 2 and first.claimed and second.claimed, "multiple nearby items collected")
	check(world.inventory.slots[0] == "rusted_blade" and world.inventory.slots[1] == "leather_armor", "distance tie uses older drop ID")
	while world.inventory.first_empty() >= 0:
		world.inventory.accept_loot("health_potion", 0)
	var full_drop = world.spawn_loot(Vector2(240, 149), "moonsteel_blade", 7)
	gold_before = world.inventory.gold
	check(world.collect_nearby_loot() == 1 and not full_drop.claimed and full_drop.gold == 0 and world.inventory.gold == gold_before + 7, "full bag collects gold and retains equipment")
	check(truths.back()["state"]["pickup_gold_delta"] == 7 and truths.back()["state"]["pickup_item_id"] == "" and not truths.back()["state"]["pickup_bundle_complete"], "partial pickup has explicit private truth")
	var records_before := observed.size()
	check(world.collect_nearby_loot() == 0 and world.inventory.gold == gold_before + 7 and observed.size() == records_before, "full bag does not spam attempts or duplicate gold")
	world.inventory.slots[7] = ""
	check(world.collect_nearby_loot() == 1 and full_drop.claimed and world.inventory.slots[7] == "moonsteel_blade", "free slot triggers automatic item collection")
	var blocked = world.spawn_loot(Vector2(154, 68), "", 5)
	player.global_position = Vector2(139, 88)
	check(world.collect_nearby_loot() == 0 and not blocked.claimed, "solid obstacle blocks pickup")
	player.global_position = Vector2(240, 149)
	var bag_drop = world.spawn_loot(player.global_position, "", 3)
	player.inventory_open = true
	world.panel = WorldScript.PanelMode.BAG
	check(world.collect_nearby_loot() == 0 and not bag_drop.claimed, "open panel pauses auto pickup")
	check(world.try_drop(7), "discard succeeds in forest")
	var discarded = world.loot_root.get_child(world.loot_root.get_child_count() - 1)
	check(discarded.auto_blocked and discarded.gold == 0, "discard starts blocked with zero gold")
	player.inventory_open = false
	check(world.collect_nearby_loot() == 1 and not discarded.claimed, "discard is not instantly recollected")
	player.global_position = Vector2(280, 149)
	world.collect_nearby_loot()
	check(not discarded.auto_blocked, "leaving pickup range rearms discard")
	player.global_position = Vector2(240, 149)
	check(world.collect_nearby_loot() == 1 and discarded.claimed and world.inventory.slots[7] == "moonsteel_blade", "returning to discard collects once")
	check(observed.back()["action_type"] == "auto_pickup" and observed.back()["payload"].is_empty() and not observed.back().has("state"), "auto pickup public event excludes private state")
	var bolt = Projectile.new()
	bolt.configure(player.global_position, Vector2.RIGHT, 240.0, 12, 1.0, true)
	world.actors.add_child(bolt)
	world.wave_delay = 1.0
	player.global_position = WorldScript.FOREST_GATE
	check(world.try_interact() and world.in_town and bolt.spent, "return to town clears projectiles")
	var timer: float = world.wave_delay
	var wave: int = world.wave
	world._physics_process(0.5)
	check(world.wave_delay == timer and world.wave == wave, "wave timer pauses in town")
	check(world.loot_root == town_drop.get_parent() and not town_drop.claimed and get_nodes_in_group(&"enemies").is_empty(), "town loot persists and forest actors isolated")
	player.global_position = WorldScript.TOWN_GATE
	check(world.try_interact() and not world.in_town and world.wave_delay == timer and world.wave == wave, "forest timer resumes unchanged")
	check(get_nodes_in_group(&"enemies").size() == 4 and old_enemy.hp == 17, "repeated round trip preserves monster state")
	var paired := observed.size() == truths.size()
	for i in range(mini(observed.size(), truths.size())):
		paired = paired and observed[i]["action_id"] == truths[i]["action_id"] and not observed[i].has("true_outcome")
	check(paired, "all test events paired without truth leakage")
	player.safe_zone = false
	player.immune_timer = 0.0
	player.receive_hit(9999, Vector2.ZERO)
	var dead_drop = world.spawn_loot(player.global_position, "", 2)
	check(world.ended and world.collect_nearby_loot() == 0 and not dead_drop.claimed and not world.try_interact(), "dead player cannot collect or travel")
	world.queue_free()
	await process_frame
	# Clean teardown of parked actors on a fresh adventure restart.
	var fresh = Adventure.instantiate()
	root.add_child(fresh)
	check(fresh.in_town and fresh.inventory.gold == 0 and not fresh.player.progress.can_cast(2) and fresh.wave == 1, "fresh adventure resets progression")
	fresh.queue_free()
	await process_frame
	print("SHADOWFALL_ADVENTURE: ", "PASS" if failures == 0 else "FAIL", " failures=", failures, " checks=", checks)
	quit(0 if failures == 0 else 1)
