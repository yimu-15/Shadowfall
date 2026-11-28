extends SceneTree

const World = preload("res://scripts/world/forest.gd")
const Map = preload("res://scripts/world/exploration.gd")
const Dungeon = preload("res://scripts/world/dungeon.gd")
const Scene = preload("res://scenes/dungeon_adventure.tscn")
const Zh = preload("res://scripts/ui/zh_cn.gd")
var checks := 0
var failures := 0
var public_events: Array[Dictionary] = []
var private_events: Array[Dictionary] = []

func _initialize() -> void:
	call_deferred("_run")

func check(ok: bool, title: String) -> void:
	checks += 1
	if ok: print("PASS: ", title)
	else:
		failures += 1
		printerr("FAIL: ", title)

func enemies(key: String, i: int) -> Array[Node]:
	var result: Array[Node] = []
	for enemy in get_nodes_in_group(&"enemies"):
		if not enemy.is_queued_for_deletion() and int(enemy.get_meta(key,-1)) == i:
			result.append(enemy)
	return result

func freeze_all(nodes: Array[Node]) -> void:
	for enemy in nodes:
		enemy.set_physics_process(false)

func clear_all(nodes: Array[Node], source: Vector2) -> void:
	for enemy in nodes:
		enemy.receive_hit(1000,source)

func _run() -> void:
	var world = Scene.instantiate()
	root.add_child(world)
	world.set_physics_process(false)
	var player = world.player
	player.set_physics_process(false)
	var map = world.exploration
	var dungeon = world.dungeon
	check(world.dungeon_mode and world.in_town and not world.in_dungeon,"main adventure starts in safe town")
	check(not world.gateway.enabled and dungeon.cleared_count()==0 and not world.dungeon_built,"private default and lazy dungeon construction")
	world.gateway.enabled = true
	world.gateway.observation_event.connect(func(e): public_events.append(e))
	world.gateway.truth_record.connect(func(e): private_events.append(e))
	check(not world.try_dungeon_travel(true),"town cannot travel directly to dungeon")
	player.global_position = World.TOWN_GATE
	check(world.try_interact() and not world.in_town,"town gate enters forest")
	player.global_position = Dungeon.FOREST_ENTRY
	check(not world.try_interact() and not world.in_dungeon,"locked forest gate rejects travel")
	player.global_position = Vector2(120,130)
	world.tick_exploration(0.0)
	var first := enemies("camp_id",0)
	freeze_all(first)
	check(first.size()==4,"first forest camp activated")
	clear_all(first,player.global_position)
	check(map.camps[0]["clears"]==1 and not world.dungeon_unlocked(),"one distinct camp insufficient")
	player.global_position = Vector2(540,150)
	world.tick_exploration(20.0)
	player.global_position = Vector2(120,130)
	world.tick_exploration(0.0)
	first = enemies("camp_id",0)
	freeze_all(first)
	clear_all(first,player.global_position)
	check(map.camps[0]["clears"]==2 and not world.dungeon_unlocked(),"repeated camp does not count twice")
	player.global_position = Vector2(570,150)
	world.tick_exploration(0.0)
	var second := enemies("camp_id",1)
	freeze_all(second)
	check(second.size()==4,"second forest camp activated")
	clear_all(second,player.global_position)
	check(world.dungeon_unlocked(),"two distinct cleared camps unlock dungeon")
	check(not world.try_dungeon_travel(true),"unlocked gate still requires proximity")
	player.global_position = Vector2(245,265)
	world.tick_exploration(0.0)
	var third := enemies("camp_id",2)
	freeze_all(third)
	check(third.size()==4,"third camp active before dungeon travel")
	if third.is_empty():
		world.free()
		quit(1)
		return
	var held = third[0]
	held.hp = 7
	var forest_remaining: int = world.remaining
	var forest_nav = world.navigation
	var forest_loot = world.loot_root
	var before_visited: int = map.visited.size()
	var before_timer: float = map.camps[1]["timer"]
	var before_exp: int = player.stats.exp
	world.inventory.gold = 123
	player.global_position = Dungeon.FOREST_ENTRY
	player.inventory_open = true
	check(not world.try_dungeon_travel(true),"open bag blocks travel")
	player.inventory_open = false
	check(world.try_interact() and world.in_dungeon and not world.in_town,"E enters unlocked dungeon")
	check(world.player==player and world.inventory.gold==123 and player.stats.exp==before_exp,"same player and progression")
	check(world.navigation!=forest_nav and world.navigation.grid.region==Dungeon.GRID,"separate dungeon navigation")
	check(world.remaining==0 and world.dungeon_forest_enemies.size()==forest_remaining and not held.is_inside_tree(),"forest actors parked and counter isolated")
	check(world.loot_root!=forest_loot and not forest_loot.visible and world.dungeon_loot.visible,"region loot isolated")
	check(world.get_node("Walls").get_child_count()==16,"four boundary walls ten obstacles two gates")
	check(world.navigation.find_path(Vector2(280,270),Vector2(360,270)).is_empty(),"sealed first gate disconnects navigation")
	check(not world.navigation.line_clear(Vector2(300,270),Vector2(340,270)),"sealed gate blocks sight")
	await physics_frame
	await physics_frame
	player.global_position = Vector2(280,270)
	var collision = player.move_and_collide(Vector2(70,0))
	check(collision!=null and player.global_position.x<312,"actual player body blocked by sealed gate")
	player.global_position = Vector2(160,270)
	world.tick_dungeon(0.0)
	var room0 := enemies("dungeon_room",0)
	freeze_all(room0)
	check(room0.size()==4 and dungeon.rooms[0]["phase"]=="active","first room activates four enemies")
	check(room0.all(func(e): return e.hp==roundi(e.base_hp*1.45) and world.navigation.center_clear(e.global_position)),"first room scaled HP and legal spawns")
	world.tick_dungeon(2.0)
	check(enemies("dungeon_room",0).size()==4,"no duplicate room spawn")
	world._spawn_dungeon_room(1)
	check(enemies("dungeon_room",1).is_empty(),"locked second room cannot spawn")
	player.global_position = dungeon.chest_at(0)
	check(not world.try_dungeon_chest(0),"uncleared dungeon chest rejected")
	check(not world.try_open_chest(0),"forest chest transaction blocked in dungeon")
	clear_all(room0,player.global_position)
	check(dungeon.rooms[0]["phase"]=="cleared" and dungeon.room_unlocked(1) and world.remaining==0,"first clear unlocks second room")
	check(world.navigation.walk_clear(Vector2(280,270),Vector2(360,270)) and not world.navigation.line_clear(Vector2(600,270),Vector2(680,270)),"only first gate opens in navigation")
	await physics_frame
	await physics_frame
	player.global_position = Vector2(280,270)
	check(player.move_and_collide(Vector2(80,0))==null and player.global_position.x>328,"actual gate collider removed")
	player.global_position = dungeon.chest_at(0)
	var gold_before: int = world.inventory.gold
	var drops_before: int = world.loot_root.get_child_count()
	check(world.try_interact() and dungeon.rooms[0]["opened"],"E opens cleared dungeon chest")
	check(world.loot_root.get_child_count()==drops_before+1 and world.inventory.gold==gold_before,"chest uses ground loot not direct credit")
	var chest = world.loot_root.get_child(world.loot_root.get_child_count()-1)
	check(chest.item_id=="warden_armor" and chest.gold==30,"first chest fixed reward")
	check(not world.try_dungeon_chest(0) and world.loot_root.get_child_count()==drops_before+1,"chest cannot duplicate")
	# Isolate chest from kill drops to verify the existing auto collector.
	for drop in world.loot_root.get_children():
		if drop!=chest: drop.position=Vector2(40,480)
	check(world.collect_nearby_loot()==1 and world.inventory.gold==gold_before+30 and world.inventory.slots.has("warden_armor"),"dungeon chest reward auto collected")
	player.global_position = Vector2(480,270)
	world.tick_dungeon(0.0)
	var room1 := enemies("dungeon_room",1)
	freeze_all(room1)
	check(room1.size()==4 and room1.all(func(e): return e.hp==roundi(e.base_hp*1.6)),"second room rank five")
	if room1.is_empty():
		world.free()
		quit(1)
		return
	var held_dungeon = room1[0]
	held_dungeon.hp = 9
	var dungeon_loot = world.loot_root
	world.tick_exploration(100.0)
	check(map.visited.size()==before_visited and float(map.camps[1]["timer"])==before_timer,"forest exploration frozen in dungeon")
	player.global_position = Dungeon.EXIT
	check(world.try_interact() and not world.in_dungeon and world.navigation==forest_nav,"return restores forest navigation")
	check(held.is_inside_tree() and held.hp==7 and world.remaining==forest_remaining and not held_dungeon.is_inside_tree(),"forest enemy identity HP and count restored")
	check(world.loot_root==forest_loot and not dungeon_loot.visible,"forest loot restored and dungeon loot hidden")
	player.global_position = World.FOREST_GATE
	check(world.try_interact() and world.in_town,"forest can still return to town")
	player.global_position = World.TOWN_GATE
	check(world.try_interact() and not world.in_town,"town can still return to forest")
	player.global_position = Dungeon.FOREST_ENTRY
	check(world.try_interact() and world.in_dungeon and held_dungeon.is_inside_tree() and held_dungeon.hp==9,"dungeon enemy identity and HP persist after town round trip")
	check(world.remaining==4 and dungeon.rooms[0]["opened"] and dungeon.room_unlocked(1),"dungeon counter chest and gate state restored")
	check(world.navigation.walk_clear(Vector2(280,270),Vector2(360,270)),"opened gate remains open")
	player.global_position = Vector2(480,270)
	clear_all(room1,player.global_position)
	check(dungeon.room_unlocked(2) and world.navigation.walk_clear(Vector2(600,270),Vector2(680,270)),"second clear opens final room")
	player.global_position = dungeon.chest_at(1)
	check(world.try_dungeon_chest(1),"second chest opens")
	player.global_position = Vector2(800,270)
	world.tick_dungeon(0.0)
	var room2 := enemies("dungeon_room",2)
	freeze_all(room2)
	check(room2.size()==4 and room2.filter(func(e): return e.base_hp==90).size()==2,"final room has two elites")
	check(room2.all(func(e): return e.hp==roundi(e.base_hp*1.75)),"final room rank six")
	check(dungeon.cleared_count()==2 and not dungeon.snapshot()["boss_gate_unlocked"],"boss seal locked before final clear")
	clear_all(room2,player.global_position)
	check(dungeon.cleared_count()==3 and dungeon.snapshot()["boss_gate_unlocked"] and world.remaining==0,"final clear unlocks boss seal")
	player.global_position = dungeon.chest_at(2)
	check(world.try_interact(),"final chest opens")
	var final_chest = world.loot_root.get_child(world.loot_root.get_child_count()-1)
	check(final_chest.item_id=="sunforged_blade" and final_chest.gold==80,"final chest legendary weapon and gold")
	check(not world.try_dungeon_chest(2),"final reward once only")
	world.tick_dungeon(100.0)
	check(enemies("dungeon_room",2).is_empty(),"cleared dungeon rooms do not respawn")
	player.global_position = Dungeon.BOSS_GATE
	check(not world.try_interact() and world.in_dungeon and dungeon.cleared_count()==3,"boss entrance preview only")
	world.update_exploration_camera()
	check(world.get_node("WorldCamera").position.x==720.0,"dungeon camera clamps to bounds")
	var snapshot: Dictionary = world.state_snapshot()
	check(snapshot["region_id"]=="dungeon" and snapshot["dungeon"]["rooms_cleared"]==3,"private snapshot region and dungeon progress")
	var paired := public_events.size()==private_events.size()
	for i in range(public_events.size()):
		if i>=private_events.size():
			paired=false
			break
		paired=paired and public_events[i]["action_id"]==private_events[i]["action_id"] and not public_events[i].has("state") and not public_events[i].has("true_outcome")
	check(paired,"dungeon travel and chest requests paired without truth leakage")
	check(Zh.FONT.get_string_size("地牢 3/3 | M",HORIZONTAL_ALIGNMENT_LEFT,-1,9).x<=105,"dungeon minimap label fits")
	world.free()
	var fresh = Scene.instantiate()
	root.add_child(fresh)
	check(fresh.in_town and not fresh.dungeon_unlocked() and fresh.dungeon.cleared_count()==0,"fresh run resets dungeon")
	fresh.free()
	print("SHADOWFALL_DUNGEON: ","PASS" if failures==0 else "FAIL"," failures=",failures," checks=",checks)
	quit(0 if failures==0 else 1)
