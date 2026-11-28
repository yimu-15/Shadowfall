extends SceneTree

const Inventory = preload("res://scripts/inventory/inventory.gd")
const Stats = preload("res://scripts/core/player_stats.gd")
const Catalog = preload("res://scripts/inventory/item_catalog.gd")
const Shop = preload("res://scripts/inventory/shop.gd")
const Progress = preload("res://scripts/combat/skill_progress.gd")
const Profile = preload("res://scripts/combat/weapon_profile.gd")
const Combat = preload("res://scripts/combat/combat.gd")
const Player = preload("res://scripts/player/player.gd")
const World = preload("res://scripts/world/forest.gd")
const Scene = preload("res://scenes/arsenal_adventure.tscn")
const Zh = preload("res://scripts/ui/zh_cn.gd")
var failures := 0
var checks := 0
var public_events: Array[Dictionary] = []
var private_events: Array[Dictionary] = []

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
	var bag = Inventory.new()
	check(bag.slots.size() == 8 and Shop.count() == 9, "legacy configuration retained")
	bag.enable_expanded()
	bag.enable_expanded()
	check(bag.slots.size() == 12 and Shop.count(true) == 12, "expanded capacity and stock idempotent")
	check(Shop.item_at(9,true) == "iron_greatsword" and Shop.item_at(10,true) == "ember_staff" and Shop.item_at(11,true) == "dusk_twins" and Shop.item_at(12,true) == "", "expanded stock row IDs")
	check(Catalog.bonus("iron_greatsword") == 9 and Catalog.bonus("ember_staff") == 12 and Catalog.bonus("dusk_twins") == 14, "new weapon bonuses")
	check(Zh.item_name("iron_greatsword") == "霜铁巨剑" and Zh.item_name("ember_staff") == "余烬法杖" and Zh.item_name("dusk_twins") == "暮光双刃", "new names localized")
	for i in range(6):
		bag.accept_loot("health_potion",0)
	check(bag.quantity(0) == 5 and bag.quantity(1) == 1 and bag.potion_count() == 6, "five potion stack limit")
	while bag.first_empty() >= 0:
		bag.accept_loot("leather_armor",0)
	check(bag.first_empty() == -1 and bag.can_accept("health_potion") and not bag.can_accept("iron_greatsword"), "partial stack fits full bag")
	bag.gold = 10
	check(Shop.buy(bag,0) and bag.quantity(1) == 2 and bag.gold == 0, "buy potion into full bag partial stack")
	check(Shop.sell(bag,0) and bag.quantity(0) == 4 and bag.gold == 5, "sale removes exactly one potion")
	var stats = Stats.new()
	stats.hp = 40
	check(bag.use_potion(0,stats) and stats.hp == 75 and bag.quantity(0) == 3, "use removes one and heals 35")
	var snap: Dictionary = bag.snapshot()
	bag.remove_one(0)
	check(snap["inventory_quantities"][0] == 3 and bag.quantity(0) == 2, "quantity snapshot independent")
	stats.hp = stats.max_hp
	check(not bag.use_potion(0,stats) and bag.quantity(0) == 2, "full HP cannot consume stack")
	check(not bag.remove_one(-1) and not bag.remove_one(12), "invalid stack indexes rejected")
	while bag.can_accept("health_potion"):
		bag.accept_loot("health_potion",0)
	bag.gold=10
	check(bag.potion_count()==10 and not Shop.buy(bag,0) and bag.gold==10, "full stacks and full bag reject purchase")
	check(bag.accept_loot("",7) and bag.gold==17, "full stacks never block gold only")
	var old_rng := RandomNumberGenerator.new()
	var new_rng := RandomNumberGenerator.new()
	old_rng.seed=1731
	new_rng.seed=1731
	var consistent := true
	var seen: Dictionary = {}
	for i in range(1,1001):
		var old_drop := Catalog.roll_drop(i,old_rng)
		var new_drop := Catalog.roll_drop(i,new_rng,true)
		consistent = consistent and old_drop["gold"]==new_drop["gold"] and old_rng.state==new_rng.state
		if not old_drop["item_id"].is_empty():
			consistent = consistent and old_drop["item_id"]==new_drop["item_id"]
		seen[new_drop["item_id"]]=true
	check(consistent, "drop expansion preserves old outcomes and RNG draw count")
	check(seen.has("iron_greatsword") and seen.has("ember_staff") and seen.has("dusk_twins"), "all new weapons obtainable from deterministic drops")
	var profile_origin := Vector2.ZERO
	check(not Combat.in_arc(profile_origin, Vector2.RIGHT, Vector2(48,0)) and Combat.in_arc(profile_origin, Vector2.RIGHT, Vector2(48,0),Profile.reach("iron_greatsword"),Profile.half_angle("iron_greatsword")), "greatsword longer reach")
	check(Profile.windup("iron_greatsword") + Profile.recovery("iron_greatsword") > 0.36 and Profile.windup("dusk_twins") + Profile.recovery("dusk_twins") < 0.36, "distinct attack timing")
	var progress = Progress.new()
	progress.enable_expanded()
	progress.enable_expanded()
	check(progress.unlocked.size() == 6 and progress.row_count() == 16 and not progress.can_cast(3), "new skills locked and 16 upgrade rows")
	check(progress.row_slot(7)==3 and progress.row_slot(10)==4 and progress.row_slot(13)==5 and progress.row_slot(16)==-1, "stable new unlock rows")
	bag.gold = 99
	check(not progress.purchase(7,bag) and bag.gold==99 and not progress.purchase(8,bag), "locked and unaffordable purchases rejected")
	bag.gold = 500
	check(progress.purchase(7,bag) and progress.purchase(10,bag) and progress.purchase(13,bag) and bag.gold==150, "three exact unlock debits")
	check(not progress.purchase(7,bag) and bag.gold==150, "no duplicate unlock")
	check(progress.purchase(8,bag) and progress.power(3,12)==36 and progress.purchase(9,bag) and is_equal_approx(progress.reach(3),94.3), "new skill independent damage and range")
	check(progress.damage_rank[4]==0 and progress.range_rank[5]==0, "other skill ranks unchanged")
	var world = Scene.instantiate()
	root.add_child(world)
	world.set_physics_process(false)
	var player = world.player
	player.set_physics_process(false)
	check(world.in_town and world.expanded_gear_mode and world.quest_mode and world.inventory.slots.size()==12 and player.skill_cooldowns.size()==6, "new main scene integration")
	check(InputMap.has_action(&"skill_4") and InputMap.has_action(&"skill_5") and InputMap.has_action(&"skill_6"), "new key bindings")
	check(not world.gateway.enabled, "research disabled by default")
	world.gateway.enabled = true
	world.gateway.observation_event.connect(func(e): public_events.append(e))
	world.gateway.truth_record.connect(func(e): private_events.append(e))
	world.inventory.gold = 1000
	player.global_position = World.MERCHANT
	check(world.try_interact() and world.panel == World.PanelMode.BUY, "merchant opens expanded stock")
	check(world.try_buy(9) and world.try_buy(10) and world.try_buy(11) and world.inventory.gold==707, "three new weapons bought through real transactions")
	world.shop_row=11
	world.move_panel_selection(1)
	check(world.shop_row==0, "expanded stock wraps")
	player.inventory_open=false
	player.global_position=World.MENTOR
	check(world.try_interact() and world.panel==World.PanelMode.SKILLS, "mentor opens expanded skills")
	check(world.try_skill_purchase(7) and world.try_skill_purchase(10) and world.try_skill_purchase(13) and world.inventory.gold==357, "all new skills unlock through mentor")
	world.skill_row=15
	world.move_panel_selection(1)
	check(world.skill_row==0, "expanded skill rows wrap")
	player.inventory_open=false
	player.global_position=World.TOWN_GATE
	check(world.try_interact() and not world.in_town and player.progress.can_cast(5), "skill and inventory persist during travel")
	player.global_position=Vector2(120,130)
	world.tick_exploration(0.0)
	var enemies := get_nodes_in_group(&"enemies")
	check(enemies.size()==4, "real camp activated")
	if enemies.size()!=4:
		world.free()
		quit(1)
		return
	for enemy in enemies:
		enemy.set_physics_process(false)
		enemy.global_position=Vector2(390,90)
		enemy.hp=300
		enemy.max_hp=300
	var a = enemies[0]
	var b = enemies[1]
	player.global_position=Vector2(240,149)
	a.global_position=Vector2(288,149)
	b.global_position=Vector2(263,186)
	player.crit_chance=0.0
	check(world.try_equip(0) and player.weapon_id=="iron_greatsword", "greatsword equipped")
	check(player.try_attack(Vector2.RIGHT) and is_equal_approx(player.action_timer,0.25), "greatsword real windup")
	player.advance_action(0.10)
	check(a.hp==300 and b.hp==300,"greatsword no premature impact")
	player.advance_action(0.15)
	check(a.hp==279 and b.hp==279 and a.slow_timer>0.0, "greatsword actual wide multi-hit")
	player.advance_action(1.0)
	check(world.try_equip(1) and player.weapon_id=="ember_staff", "staff equipped")
	a.global_position=Vector2(305,149)
	b.global_position=Vector2(330,149)
	check(player.try_attack(Vector2.RIGHT),"staff attack accepted")
	player.advance_action(0.18)
	check(a.hp==255 and b.hp==279,"staff hits closest aligned target only")
	player.advance_action(1.0)
	check(world.try_equip(2) and player.weapon_id=="dusk_twins", "dual blades equipped")
	a.global_position=Vector2(265,149)
	b.global_position=Vector2(290,149)
	check(player.try_attack(Vector2.RIGHT) and is_equal_approx(player.action_timer,0.06), "dual blade rapid windup")
	player.advance_action(0.06)
	check(a.hp==229 and b.hp==279 and a.slow_timer>0.0 and a.knockback.length()>100.0, "dual blade short reach and combined effects")
	player.advance_action(0.16)
	check(player.action==Player.Action.READY,"dual blade rapid recovery")
	player.stats.mp=60.0
	a.global_position=Vector2(305,149)
	b.global_position=Vector2(317,149)
	check(player.try_skill(3,Vector2.RIGHT) and a.hp==164 and b.hp==214 and player.stats.mp==32.0, "fire actual wider radial damage")
	check(player.flash_slot==3 and is_equal_approx(player.flash_radius,82.0), "fire visual range tracks skill")
	player.advance_action(1.0)
	player.stats.hp=40
	player.stats.mp=60.0
	a.global_position=Vector2(270,149)
	b.global_position=Vector2(330,149)
	check(player.try_skill(4,Vector2.RIGHT) and a.hp==129 and b.hp==214 and player.stats.hp==48, "life drain heals from actual damage")
	player.advance_action(3.0)
	a.global_position=Vector2(390,90)
	player.stats.hp=40
	player.stats.mp=60.0
	check(player.try_skill(4,Vector2.RIGHT) and player.stats.hp==40, "miss grants no life drain")
	player.advance_action(3.0)
	player.stats.mp=60.0
	a.global_position=Vector2(305,149)
	check(player.try_skill(5,Vector2.RIGHT) and player.stats.mp==38.0, "sword wave consumes MP and commits")
	var bolts := get_nodes_in_group(&"projectiles")
	check(bolts.size()==1 and bolts[0].sword_wave and bolts[0].damage==52 and bolts[0].weapon_id=="dusk_twins", "wave snapshots damage and weapon")
	if bolts.size()==1:
		bolts[0].set_physics_process(false)
		await physics_frame
		await physics_frame
		bolts[0]._physics_process(0.35)
	check(a.hp==77,"sword wave actual swept ray hit")
	player.advance_action(3.0)
	player.global_position=Vector2(120,97)
	a.global_position=Vector2(190,97)
	check(Combat.strike(self,player.global_position,Vector2.RIGHT,10,false,"ember_staff")==0 and a.hp==77,"staff cannot attack through tree obstacle")
	player.global_position=Vector2(240,149)
	# Fill all slots except one potion stack, then collect and discard one unit.
	var inv = world.inventory
	inv.accept_loot("health_potion",0)
	var potion_index: int = inv.potion_slot()
	while inv.first_empty()>=0:
		inv.accept_loot("leather_armor",0)
	var dropped = world.spawn_loot(player.global_position,"health_potion",7)
	var before_gold: int = inv.gold
	check(world.collect_nearby_loot()==1 and inv.quantity(potion_index)==2 and inv.gold==before_gold+7 and dropped.claimed, "full bag partial stack auto pickup")
	player.inventory_open=true
	world.panel=World.PanelMode.BAG
	check(world.try_drop(potion_index) and inv.quantity(potion_index)==1 and inv.gold==before_gold+7, "discard removes one without generating gold")
	var discard = world.loot_root.get_child(world.loot_root.get_child_count()-1)
	check(discard.item_id=="health_potion" and discard.gold==0 and discard.auto_blocked, "discard uses one recoverable unit")
	player.inventory_open=false
	check(world.collect_nearby_loot()==0,"discard cannot immediately re-collect")
	player.global_position=Vector2(240,200)
	world.collect_nearby_loot()
	player.global_position=Vector2(240,149)
	check(world.collect_nearby_loot()==1 and inv.quantity(potion_index)==2, "discard rearmed and picked up once")
	check(world.state_snapshot()["inventory_quantities"][potion_index]==2 and world.state_snapshot()["skill_unlocked"].size()==6, "private snapshot includes expanded state")
	var paired := public_events.size()==private_events.size()
	for i in range(mini(public_events.size(),private_events.size())):
		paired=paired and public_events[i]["action_id"]==private_events[i]["action_id"] and not public_events[i].has("state") and not public_events[i].has("true_outcome")
	check(paired,"paired research events without truth leakage")
	world.free()
	var fresh = Scene.instantiate()
	root.add_child(fresh)
	check(fresh.inventory.gold==0 and fresh.inventory.potion_count()==0 and not fresh.player.progress.can_cast(5),"new run resets expanded progression")
	fresh.free()
	print("SHADOWFALL_ARSENAL: ","PASS" if failures==0 else "FAIL"," failures=",failures," checks=",checks)
	quit(0 if failures==0 else 1)
