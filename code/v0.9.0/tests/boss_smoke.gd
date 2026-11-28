extends SceneTree

const Scene = preload("res://scenes/boss_adventure.tscn")
const Legacy = preload("res://scenes/polished_adventure.tscn")
const World = preload("res://scripts/world/forest.gd")
const Dungeon = preload("res://scripts/world/dungeon.gd")
const Boss = preload("res://scripts/enemy/boss.gd")
const Player = preload("res://scripts/player/player.gd")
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
		printerr("FAIL: ",title)

func live_enemies() -> Array[Node]:
	var result: Array[Node] = []
	for enemy in get_nodes_in_group(&"enemies"):
		if not enemy.is_queued_for_deletion(): result.append(enemy)
	return result

func guards() -> Array[Node]:
	var result: Array[Node] = []
	for enemy in live_enemies():
		if enemy.has_meta("boss_guard"): result.append(enemy)
	return result

func shots() -> Array[Node]:
	var result: Array[Node] = []
	for bolt in get_nodes_in_group(&"projectiles"):
		if not bolt.spent and not bolt.is_queued_for_deletion(): result.append(bolt)
	return result

func clear_enemies(at: Vector2) -> void:
	for enemy in live_enemies():
		enemy.set_physics_process(false)
		enemy.receive_hit(10000,at)

func total_xp(stats) -> int:
	var value: int = stats.exp
	for level in range(1,stats.level): value += 36+(level-1)*12
	return value

func _run() -> void:
	var old = Legacy.instantiate()
	root.add_child(old)
	check(not old.boss_mode and not old.state_snapshot().has("boss"),"legacy scene retains original snapshot")
	old.free()
	await process_frame
	var world = Scene.instantiate()
	root.add_child(world)
	world.smoke_mode = true
	world.set_physics_process(false)
	var p = world.player
	p.set_physics_process(false)
	check(world.boss_mode and world.presentation_mode and world.in_town,"boss adventure main mode")
	check(not world.gateway.enabled and not world.boss_started and not world.boss_defeated,"clean private initial encounter")
	world.gateway.enabled = true
	world.gateway.observation_event.connect(func(e): public_events.append(e))
	world.gateway.truth_record.connect(func(e): private_events.append(e))
	check(not world.try_start_boss(),"town cannot summon boss")
	p.global_position = World.TOWN_GATE
	check(world.try_interact(),"travel to forest")
	p.global_position = Vector2(120,130)
	world.tick_exploration(0.0)
	check(live_enemies().size()==4,"first camp activated")
	clear_enemies(p.global_position)
	p.global_position = Vector2(570,150)
	world.tick_exploration(0.0)
	check(live_enemies().size()==4,"second camp activated")
	clear_enemies(p.global_position)
	p.global_position = Dungeon.FOREST_ENTRY
	check(world.try_interact() and world.in_dungeon,"actual forest clears unlock dungeon")
	p.global_position = Dungeon.BOSS_GATE
	check(not world.try_interact() and not world.boss_started,"sealed boss rejects early activation")
	for i in range(3):
		p.global_position = Dungeon.CENTERS[i]
		world.tick_dungeon(0.0)
		check(live_enemies().size()==4,"room %d activates" % (i+1))
		clear_enemies(p.global_position)
		check(world.dungeon.rooms[i]["phase"]=="cleared","room %d clears" % (i+1))
	check(world.dungeon.cleared_count()==3 and world.remaining==0,"all three rooms cleared")
	check(not world.try_start_boss(),"remote activation rejected")
	p.global_position = Dungeon.BOSS_GATE
	p.inventory_open = true
	check(not world.try_start_boss(),"open panel rejects boss activation")
	p.inventory_open = false
	var rng_before := [world.rng.state,world.loot_rng.state,p.combat_rng.state]
	check(world.try_interact() and world.boss_started,"E activates boss once")
	var boss = world.boss_actor
	if not is_instance_valid(boss):
		world.free()
		quit(1)
		return
	boss.set_physics_process(false)
	check(boss.hp==600 and boss.stage==1 and world.remaining==1,"boss initial HP and counter")
	check(world.navigation.center_clear(boss.global_position) and boss.global_position==World.BOSS_SPAWN,"boss legal spawn")
	check(not world.try_start_boss() and world.boss_actor==boss and world.remaining==1,"duplicate summon rejected")
	check(rng_before==[world.rng.state,world.loot_rng.state,p.combat_rng.state],"boss spawn consumes no RNG")
	p.global_position = boss.global_position+Vector2(30,0)
	boss.attack_timer = 0.0
	var hp_before: int = p.stats.hp
	check(boss.try_begin_attack() and boss.pattern=="slam","stage one slam begins")
	boss.advance_warning(0.2)
	check(p.stats.hp==hp_before,"slam warning does no early damage")
	p.crit_chance = 0.0
	var power: int = p.stats.effective_damage()
	check(p.try_attack(Vector2.LEFT),"real player attack accepted")
	p.advance_action(0.10)
	check(boss.hp==600-power and boss.warning_timer>0.0,"real hit damages boss without interrupting warning")
	p.advance_action(0.26)
	boss.advance_warning(1.0)
	check(p.stats.hp==hp_before-24,"slam commits actual damage")
	p.advance_action(1.0)
	boss.attack_timer = 0.0
	check(boss.try_begin_attack(),"second slam accepted")
	p.global_position = boss.global_position+Vector2(90,0)
	hp_before = p.stats.hp
	boss.advance_warning(1.0)
	check(p.stats.hp==hp_before,"leave slam radius avoids damage")
	check(boss.receive_hit(10000,p.global_position) and boss.hp==420 and boss.stage==2,"burst capped at first phase threshold")
	check(boss.transition_timer>0.0 and boss.warning_timer==0.0,"transition cancels prior warning")
	check(not boss.receive_hit(100,p.global_position) and boss.hp==420,"transition rejects damage")
	check(not boss.try_begin_attack(),"transition rejects attack")
	boss._physics_process(0.9)
	check(is_zero_approx(boss.transition_timer),"transition ends after elapsed time")
	boss.attack_timer = 0.0
	p.global_position = boss.global_position+Vector2(30,0)
	check(boss.try_begin_attack() and boss.pattern=="slam" and boss.attack_damage==30,"stage two stronger slam")
	p.stats.stamina=100.0
	check(p.try_roll(Vector2.RIGHT),"player roll before boss impact")
	hp_before=p.stats.hp
	boss.advance_warning(1.0)
	check(p.stats.hp==hp_before,"roll immunity rejects boss slam")
	p.advance_action(1.0)
	boss.attack_timer=0.0
	p.global_position=boss.global_position+Vector2(60,0)
	check(boss.try_begin_attack() and boss.pattern=="fan" and boss.shot_directions().size()==3,"stage two fan locks three directions")
	check(shots().is_empty(),"fan warning spawns no early projectile")
	var aim: Vector2=boss.locked_direction
	p.global_position=boss.global_position+Vector2(0,60)
	boss.advance_warning(1.0)
	var fan := shots()
	for bolt in fan: bolt.set_physics_process(false)
	check(fan.size()==3 and fan.any(func(b): return b.direction.is_equal_approx(aim)),"fan preserves original aim")
	p.global_position=boss.global_position+Vector2(60,0)
	await physics_frame
	await physics_frame
	hp_before=p.stats.hp
	if fan.size()==3: fan[1]._physics_process(0.5)
	check(p.stats.hp==hp_before-18,"boss projectile swept ray hits player")
	for bolt in fan:
		if is_instance_valid(bolt):
			bolt.spent=true
			bolt.queue_free()
	p.advance_action(1.0)
	check(boss.receive_hit(10000,p.global_position) and boss.hp==210 and boss.stage==3,"burst capped at second threshold")
	var summoned := guards()
	for guard in summoned: guard.set_physics_process(false)
	check(summoned.size()==2 and world.boss_summoned and world.remaining==3,"phase three summons two guards once")
	check(summoned.all(func(e): return world.navigation.center_clear(e.global_position) and e.hp==77),"guards scaled HP and safe spawn")
	check(not boss.receive_hit(10000,p.global_position) and guards().size()==2,"phase transition prevents repeat summons")
	boss._physics_process(0.9)
	boss.attack_timer=0.0
	p.global_position=boss.global_position+Vector2(50,0)
	check(boss.try_begin_attack() and boss.pattern=="shock" and boss.impact_distance==72,"stage three shock range")
	hp_before=p.stats.hp
	boss.advance_warning(1.0)
	check(p.stats.hp==hp_before-36,"shock actual damage beyond slam radius")
	p.advance_action(1.0)
	boss.attack_timer=0.0
	check(boss.try_begin_attack() and boss.pattern=="ring" and boss.shot_directions().size()==12,"stage three radial warning")
	boss.advance_warning(1.0)
	var ring:=shots()
	for bolt in ring: bolt.set_physics_process(false)
	check(ring.size()==12 and ring.all(func(b): return not b.friendly),"twelve hostile projectiles")
	p.global_position=Dungeon.EXIT
	check(world.try_interact() and not world.in_dungeon and not boss.is_inside_tree(),"retreat parks boss")
	check(shots().is_empty(),"retreat consumes hostile projectiles")
	p.global_position=World.FOREST_GATE
	check(world.try_interact() and world.in_town,"return to town for supplies")
	p.global_position=World.REST
	world.try_interact()
	p.global_position=World.TOWN_GATE
	check(world.try_interact(),"return to forest")
	p.global_position=Dungeon.FOREST_ENTRY
	check(world.try_interact() and world.in_dungeon,"return to dungeon")
	check(world.boss_actor==boss and boss.hp==210 and boss.stage==3 and guards().size()==2,"boss and guards persist after round trip")
	p.global_position=boss.global_position+Vector2(20,0)
	var gold: int=world.inventory.gold
	var exp_before:=total_xp(p.stats)
	var kills_before: int=world.kills
	var drops_before: int=world.loot_root.get_child_count()
	var loot_state: int=world.loot_rng.state
	check(boss.receive_hit(10000,p.global_position) and world.boss_defeated,"final damage commits victory")
	check(world.kills==kills_before+1 and total_xp(p.stats)==exp_before+120,"boss grants one kill and 120 XP")
	check(world.remaining==0 and guards().is_empty(),"victory despawns remaining guards")
	check(world.loot_root.get_child_count()==drops_before+1 and world.inventory.gold==gold,"one reward bundle no direct gold")
	var reward=world.loot_root.get_child(world.loot_root.get_child_count()-1)
	check(reward.item_id=="dawnplate" and reward.gold==180 and reward.drop_id==world.boss_reward_drop_id,"fixed legendary reward")
	check(world.loot_rng.state==loot_state,"fixed reward consumes no loot RNG")
	check(not boss.receive_hit(100,p.global_position) and world.loot_root.get_child_count()==drops_before+1,"repeat death cannot duplicate reward")
	for drop in world.loot_root.get_children():
		if drop!=reward: drop.position=Vector2(40,480)
	p.global_position=reward.global_position
	check(world.collect_nearby_loot()==1 and world.inventory.gold==gold+180 and world.inventory.slots.has("dawnplate"),"reward collected via standard auto pickup")
	p.global_position=Dungeon.BOSS_GATE
	check(not world.try_interact() and world.boss_defeated,"victorious seal cannot reactivate")
	var state: Dictionary=world.state_snapshot()
	check(state["boss"]["defeated"] and state["boss"]["hp"]==0 and state["boss"]["stage"]==3,"private boss victory snapshot")
	var ids: Dictionary={}
	var paired:=public_events.size()==private_events.size()
	for e in public_events:
		ids[e["action_id"]]=true
		paired=paired and not e.has("state") and not e.has("true_outcome")
	for e in private_events:
		paired=paired and ids.has(e["action_id"])
		ids.erase(e["action_id"])
	check(paired and ids.is_empty(),"all requests paired without truth leakage")
	world.free()
	await process_frame
	var fresh=Scene.instantiate()
	root.add_child(fresh)
	check(not fresh.boss_started and not fresh.boss_defeated and fresh.boss_reward_drop_id==-1,"new run resets boss")
	fresh.free()
	print("SHADOWFALL_BOSS: ","PASS" if failures==0 else "FAIL"," failures=",failures," checks=",checks)
	quit(0 if failures==0 else 1)
