extends SceneTree

const World = preload("res://scripts/world/forest.gd")
const Map = preload("res://scripts/world/exploration.gd")
const Scene = preload("res://scenes/exploration.tscn")
const Zh = preload("res://scripts/ui/zh_cn.gd")
var checks := 0
var failures := 0
var public_events: Array[Dictionary] = []
var private_events: Array[Dictionary] = []

func _initialize() -> void:
	call_deferred("_run")

func check(ok: bool, title: String) -> void:
	checks += 1
	if ok:
		print("PASS: ", title)
	else:
		failures += 1
		printerr("FAIL: ", title)

func camp_enemies(i: int) -> Array[Node]:
	var result: Array[Node] = []
	for enemy in get_nodes_in_group(&"enemies"):
		if not enemy.is_queued_for_deletion() and int(enemy.get_meta("camp_id", -1)) == i:
			result.append(enemy)
	return result

func _run() -> void:
	var world = Scene.instantiate()
	root.add_child(world)
	world.set_physics_process(false)
	var player = world.player
	player.set_physics_process(false)
	var map = world.exploration
	check(world.adventure_mode and world.exploration_mode and world.in_town, "new main scene starts in town")
	check(world.get_node("Walls").get_child_count() == 4 and world.parked_obstacles.size() == 14, "town walls and parked large forest walls")
	check(world.navigation.grid.region == Map.GRID, "expanded navigation grid")
	check(world.navigation.walkable == Map.WALKABLE and world.town_navigation.walkable.size == Vector2(448,196), "region bounds independent")
	check(world.get_node("Ground").get_used_cells().size() == 2040, "expanded procedural tile map")
	check(get_nodes_in_group(&"enemies").is_empty() and world.parked_enemies.is_empty(), "no combat spawned in town")
	check(map.visited.is_empty() and map.percent() == 0, "initial exploration empty")
	check(map.camps.size() == 4 and not world.gateway.enabled, "four independent camps and private default")
	var has_m := false
	for event in InputMap.action_get_events(&"map_toggle"):
		if event is InputEventKey and event.physical_keycode == KEY_M:
			has_m = true
	check(has_m, "M map action installed")
	world.inventory.gold = 33
	player.stats.exp = 5
	var old_player = player
	world.gateway.enabled = true
	world.gateway.observation_event.connect(func(record: Dictionary): public_events.append(record))
	world.gateway.truth_record.connect(func(record: Dictionary): private_events.append(record))
	player.global_position = World.TOWN_GATE
	check(world.try_interact() and not world.in_town, "town gate enters large forest")
	check(world.get_node("Walls").get_child_count() == 14 and world.parked_obstacles.is_empty(), "forest walls restored")
	check(world.player == old_player and world.inventory.gold == 33 and player.stats.exp == 5, "same player and progress across travel")
	world.tick_exploration(0.0)
	check(map.visited.size() == 1 and map.percent() == 0, "visited cells count unique positions with floor percentage")
	check(world.remaining == 0, "entry area has no active encounter")
	player.global_position = Vector2(120,130)
	world.tick_exploration(0.0)
	var first := camp_enemies(0)
	check(first.size() == 4 and map.camps[0]["phase"] == "active", "nearby camp activated")
	for enemy in first:
		enemy.set_physics_process(false)
	check(map.camps[0]["discovered"] and not map.camps[1]["discovered"], "only nearby camp discovered")
	check(world.remaining == 4 and first.all(func(e): return e.hp == 30 and world.navigation.center_clear(e.global_position)), "first camp base stats and valid positions")
	world.tick_exploration(1.0)
	check(camp_enemies(0).size() == 4, "active camp does not duplicate spawn")
	check(map.visited.size() == 2 and map.percent() == 1, "exploration progress not time dependent")
	player.global_position = map.chest_at(0)
	check(not world.try_open_chest(0), "uncleared chest rejected")
	for enemy in first:
		enemy.receive_hit(1000, player.global_position)
	check(map.camps[0]["phase"] == "cleared" and map.camps[0]["clears"] == 1 and world.remaining == 0, "last kill clears camp exactly once")
	check(map.completed == 1 and world.kills == 4 and world.wave_delay < 0, "camp clear does not start global wave")
	var before_gold: int = world.inventory.gold
	var before_drops: int = world.loot_root.get_child_count()
	check(world.try_interact(), "E opens cleared camp chest")
	check(map.camps[0]["opened"] and world.loot_root.get_child_count() == before_drops + 1 and world.inventory.gold == before_gold, "chest spawns loot without direct credit")
	var chest = world.loot_root.get_child(world.loot_root.get_child_count() - 1)
	check(chest.item_id == "health_potion" and chest.gold == 12, "fixed first chest reward")
	check(not world.try_open_chest(0) and world.loot_root.get_child_count() == before_drops + 1, "opened chest cannot duplicate reward")
	# Isolate chest collection from prior kill drops without modifying production rules.
	for drop in world.loot_root.get_children():
		if drop != chest:
			drop.position = Vector2(920,500)
	check(world.collect_nearby_loot() == 1 and world.inventory.gold == before_gold + 12 and world.inventory.slots.has("health_potion"), "chest reward uses normal auto collector")
	world.tick_exploration(20.0)
	check(map.camps[0]["phase"] == "cleared" and float(map.camps[0]["timer"]) == 0.0, "cooldown alone cannot respawn near player")
	player.global_position = Vector2(540,150)
	world.tick_exploration(0.0)
	check(map.camps[0]["phase"] == "dormant" and camp_enemies(0).is_empty(), "leave cleared camp to rearm")
	player.global_position = Vector2(120,130)
	world.tick_exploration(0.0)
	var respawn := camp_enemies(0)
	for enemy in respawn:
		enemy.set_physics_process(false)
	check(respawn.size() == 4 and map.camps[0]["opened"], "respawn does not reset chest")
	check(respawn.any(func(e): return e.base_hp == 48 and e.hp == 55), "camp respawn uses increased rank")
	player.global_position = Vector2(570,150)
	world.tick_exploration(0.0)
	var second := camp_enemies(1)
	for enemy in second:
		enemy.set_physics_process(false)
	check(second.size() == 4 and map.camps[1]["phase"] == "active", "second camp independent activation")
	check(world.remaining == 8 and map.camps[0]["remaining"] == 4 and map.camps[1]["remaining"] == 4, "independent camp counts")
	world.update_exploration_camera()
	check(world.get_node("WorldCamera").position == Vector2(570,150), "camera follows interior player")
	player.global_position = Vector2(920,500)
	world.update_exploration_camera()
	check(world.get_node("WorldCamera").position == Vector2(720,409), "camera clamps far corner")
	check(world.navigation.center_clear(Vector2(920,500)) and not world.navigation.center_clear(Vector2(950,500)), "expanded walkable bounds")
	var route: PackedVector2Array = world.navigation.find_path(Vector2(400,150), Vector2(490,150))
	check(not route.is_empty(), "expanded obstacle detour exists")
	var legal := not route.is_empty()
	var prev := Vector2(400,150)
	for point in route:
		legal = legal and world.navigation.walk_clear(prev, point)
		prev = point
	check(legal, "expanded route has valid body clearance")
	for enemy in second:
		enemy.receive_hit(1000, player.global_position)
	var timer: float = map.camps[1]["timer"]
	var progress_before: int = map.visited.size()
	var held_enemy = respawn[0]
	held_enemy.hp = 7
	player.global_position = World.FOREST_GATE
	check(world.try_interact() and world.in_town and world.get_node("WorldCamera").position == Vector2(240,135), "return resets town camera")
	world.tick_exploration(100.0)
	check(map.camps[1]["timer"] == timer and map.visited.size() == progress_before, "town freezes camp timers and exploration")
	check(get_nodes_in_group(&"enemies").filter(func(e): return not e.is_queued_for_deletion()).is_empty() and world.parked_enemies.size() == 4, "forest enemies isolated while in town")
	player.global_position = World.TOWN_GATE
	check(world.try_interact() and held_enemy.hp == 7 and held_enemy.is_inside_tree(), "same enemy instance and HP restored")
	check(map.camps[0]["opened"] and map.visited.size() == progress_before, "exploration and opened chest persist")
	var paired := public_events.size() == private_events.size()
	for i in range(public_events.size()):
		if i >= private_events.size():
			paired = false
			break
		paired = paired and public_events[i]["action_id"] == private_events[i]["action_id"] and not public_events[i].has("state") and not public_events[i].has("true_outcome")
	check(paired, "exploration requests and private truth paired")
	var snapshot: Dictionary = world.state_snapshot()
	check(snapshot["exploration"]["camps"][0]["opened"] and snapshot["exploration"]["visited_cells"] == progress_before, "snapshot includes exploration state")
	check(Zh.FONT.get_string_size("探索 100% | M", HORIZONTAL_ALIGNMENT_LEFT, -1, 9).x <= 105, "minimap label fits")
	world.free()
	var fresh = Scene.instantiate()
	root.add_child(fresh)
	check(fresh.exploration.visited.is_empty() and fresh.exploration.completed == 0 and not fresh.exploration.camps[0]["opened"], "new run resets exploration")
	fresh.free()
	print("SHADOWFALL_EXPLORATION: ", "PASS" if failures == 0 else "FAIL", " failures=", failures, " checks=", checks)
	quit(0 if failures == 0 else 1)
