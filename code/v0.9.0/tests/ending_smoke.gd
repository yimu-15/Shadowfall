extends SceneTree

const Scene = preload("res://scenes/ending_adventure.tscn")
const Legacy = preload("res://scenes/boss_adventure.tscn")
const World = preload("res://scripts/world/forest.gd")
const Dungeon = preload("res://scripts/world/dungeon.gd")
const Book = preload("res://scripts/quests/quest_book.gd")
const Zh = preload("res://scripts/ui/zh_cn.gd")
const FINAL := Book.FINAL_ROW
var checks := 0
var failures := 0
var public_events: Array[Dictionary] = []
var private_events: Array[Dictionary] = []

func _initialize() -> void:
	call_deferred("_run")

func check(ok: bool, title: String) -> void:
	checks += 1
	if ok: print("PASS: ",title)
	else:
		failures += 1
		printerr("FAIL: ",title)

func clear_group(key: String, id: int, at: Vector2) -> int:
	var count := 0
	for enemy in get_nodes_in_group(&"enemies"):
		if not enemy.is_queued_for_deletion() and int(enemy.get_meta(key,-1)) == id:
			enemy.set_physics_process(false)
			if enemy.receive_hit(10000,at): count += 1
	return count

func total_xp(stats) -> int:
	var value: int = stats.exp
	for level in range(1,stats.level): value += 36+(level-1)*12
	return value

func close_log(world) -> void:
	world.player.inventory_open = false
	world.panel = World.PanelMode.BAG

func travel(world, at: Vector2) -> bool:
	world.player.global_position = at
	return world.try_interact()

func _run() -> void:
	var book = Book.new()
	var metrics := {"camps":2,"rooms":3,"boss":1}
	check(book.definitions.size()==6 and not book.row_valid(FINAL),"legacy book six entries")
	book.enable_final()
	book.enable_final()
	check(book.definitions.size()==7 and Book.DEFINITIONS.size()==6,"opt-in final row does not mutate legacy catalog")
	check(book.is_main(FINAL) and not book.is_main(3) and book.status(FINAL,metrics)=="locked","final main prerequisite even if boss already defeated")
	var stats = preload("res://scripts/core/player_stats.gd").new()
	var bag = preload("res://scripts/inventory/inventory.gd").new()
	for i in range(3):
		check(book.accept(i,metrics) and book.claim(i,metrics,bag,stats),"book main prerequisite %d"%i)
	check(book.main_row()==FINAL and book.status(FINAL,metrics)=="available","final main selected after chapter three")
	check(book.accept(FINAL,metrics) and book.status(FINAL,metrics)=="ready","retroactive boss objective")
	var g: int = bag.gold
	var x := total_xp(stats)
	check(book.claim(FINAL,metrics,bag,stats) and bag.gold==g+200 and total_xp(stats)==x+150,"exact final reward")
	check(not book.claim(FINAL,metrics,bag,stats) and book.main_row()==-1,"no repeated book reward")
	var old = Legacy.instantiate()
	root.add_child(old)
	check(not old.ending_mode and old.quests.definitions.size()==6 and not old.state_snapshot().has("completion"),"legacy boss scene unchanged")
	old.free()
	var world = Scene.instantiate()
	root.add_child(world)
	world.smoke_mode = true
	world.set_physics_process(false)
	var p = world.player
	p.set_physics_process(false)
	check(world.ending_mode and world.boss_mode and world.in_town and world.quests.definitions.size()==7,"new main starts in town with seven quests")
	check(not world.gateway.enabled and not world.story_completed() and world.completion_snapshot().is_empty(),"clean private initial completion")
	check(InputMap.has_action(&"ending_view") and not world.try_open_ending(),"V action and precompletion replay rejection")
	world.advance_adventure_clock(90.5)
	world.advance_adventure_clock(-2.0)
	check(is_equal_approx(world.adventure_elapsed,90.5),"clock counts positive simulation delta only")
	world.gateway.enabled = true
	world.gateway.observation_event.connect(func(e): public_events.append(e))
	world.gateway.truth_record.connect(func(e): private_events.append(e))
	check(world.open_quest_log() and not world.try_quest_action(0,"accept"),"remote journal is read-only")
	close_log(world)
	check(travel(world,World.ELDER) and world.try_quest_action(0,"accept"),"accept chapter one at elder")
	world.move_panel_selection(-1)
	check(world.quest_row==FINAL,"seven row selection wraps")
	world.move_panel_selection(1)
	check(world.quest_row==0 and not world.try_quest_action(FINAL,"accept"),"locked final cannot be accepted")
	close_log(world)
	check(travel(world,World.TOWN_GATE),"enter forest")
	for i in range(2):
		p.global_position = Vector2(120,130) if i==0 else Vector2(570,150)
		world.tick_exploration(0.0)
		check(clear_group("camp_id",i,p.global_position)==4,"real camp %d cleared"%i)
	check(travel(world,World.FOREST_GATE) and travel(world,World.ELDER),"return to elder")
	check(world.try_quest_action(0,"claim") and world.try_quest_action(1,"accept") and world.try_quest_action(1,"claim") and world.try_quest_action(2,"accept"),"chapters one and two redeemed in sequence")
	close_log(world)
	check(travel(world,World.TOWN_GATE) and travel(world,Dungeon.FOREST_ENTRY),"enter unlocked dungeon")
	for i in range(3):
		p.global_position = Dungeon.CENTERS[i]
		world.tick_dungeon(0.0)
		check(clear_group("dungeon_room",i,p.global_position)==4,"real dungeon room %d cleared"%i)
	check(travel(world,Dungeon.EXIT) and travel(world,World.FOREST_GATE) and travel(world,World.ELDER),"return to report seal")
	check(world.try_quest_action(2,"claim") and world.quests.main_row()==FINAL,"chapter three opens finale")
	check(world.try_quest_action(FINAL,"accept") and world.quests.status(FINAL,world.quest_metrics())=="active","final accepted but boss still alive")
	check(not world.try_quest_action(FINAL,"claim") and not world.story_completed(),"cannot finish before actual boss death")
	close_log(world)
	check(travel(world,World.TOWN_GATE) and travel(world,Dungeon.FOREST_ENTRY) and travel(world,Dungeon.BOSS_GATE),"return and summon boss")
	var boss = world.boss_actor
	boss.set_physics_process(false)
	check(boss.receive_hit(10000,p.global_position) and boss.hp==420,"first threshold actual hit")
	boss._physics_process(0.9)
	check(boss.receive_hit(10000,p.global_position) and boss.hp==210,"second threshold actual hit")
	boss._physics_process(0.9)
	check(boss.receive_hit(10000,p.global_position) and world.boss_defeated,"actual final hit defeats boss")
	check(world.quests.status(FINAL,world.quest_metrics())=="ready" and not world.story_completed(),"boss victory alone not story completion")
	check(world.open_quest_log() and not world.try_quest_action(FINAL,"claim"),"cannot claim remotely after victory")
	close_log(world)
	check(travel(world,Dungeon.EXIT) and travel(world,World.FOREST_GATE) and travel(world,World.ELDER),"return for finale")
	check(world.quest_row==FINAL,"elder selects final quest")
	g=world.inventory.gold
	x=total_xp(p.stats)
	world.advance_adventure_clock(32.0)
	check(world.try_quest_action(FINAL,"claim") and world.story_completed(),"actual quest claim commits ending")
	check(world.inventory.gold==g+200 and total_xp(p.stats)==x+150,"world final reward exact")
	check(world.panel==World.PanelMode.ENDING and p.inventory_open and not world.ended,"ending panel opens without ending game")
	var result: Dictionary = world.completion_snapshot()
	check(result["elapsed_seconds"]==122 and result["boss_defeated"] and result["level"]==p.stats.level and result["gold"]==world.inventory.gold,"frozen summary uses postreward values")
	check(result["kills"]==world.kills and result["camps"]==2 and result["rooms"]==3 and result["quests_claimed"]==4 and result["quests_total"]==7,"summary real objective counts")
	check(result["visited"]==world.exploration.visited.size() and result["exploration_percent"]==world.exploration.percent(),"summary real exploration counts")
	check(private_events[-1]["state"]["completion"]==result and private_events[-1]["state"]["quest_gold_delta"]==200,"final claim truth includes committed summary")
	check(not world.try_quest_action(FINAL,"claim"),"ending panel cannot repeat reward")
	check(world.close_ending() and not p.inventory_open and not world.close_ending(),"close ending resumes control")
	var events_before := public_events.size()
	check(world.try_open_ending() and world.completion_snapshot()==result and public_events.size()==events_before,"replay is presentation only")
	world.close_ending()
	check(travel(world,World.ELDER) and not world.try_quest_action(FINAL,"claim") and world.inventory.gold==g+200,"elder repeat rejected")
	check(world.try_quest_action(3,"accept") and world.try_quest_action(3,"claim"),"side quest after completion allowed")
	close_log(world)
	check(world.completion_snapshot()==result and world.inventory.gold==g+235,"postgame reward does not change first summary")
	var copied: Dictionary=world.completion_snapshot()
	copied["kills"]=-1
	world.advance_adventure_clock(900.0)
	check(world.completion_snapshot()==result and is_equal_approx(world.adventure_elapsed,122.5),"copy isolation and stopped completion clock")
	check(travel(world,World.TOWN_GATE) and not world.try_open_ending(),"postgame forest exploration allowed and replay town only")
	p.global_position=Vector2(245,365)
	world.tick_exploration(0.0)
	check(clear_group("camp_id",2,p.global_position)==4 and world.kills>int(result["kills"]),"postgame combat remains active")
	check(world.completion_snapshot()==result,"postgame combat cannot rewrite completion")
	var ids: Dictionary={}
	var paired:=public_events.size()==private_events.size()
	for e in public_events:
		ids[e["action_id"]]=true
		paired=paired and not e.has("state") and not e.has("true_outcome")
	for e in private_events:
		paired=paired and ids.has(e["action_id"])
		ids.erase(e["action_id"])
	check(paired and ids.is_empty(),"public requests and private truths remain paired")
	check(Zh.FONT.get_string_size("首次通关记录 · 回镇按V回顾 · 本局尚无磁盘存档",HORIZONTAL_ALIGNMENT_LEFT,-1,9).x<=390,"ending footer fits")
	world.free()
	await process_frame
	var fresh = Scene.instantiate()
	root.add_child(fresh)
	check(not fresh.story_completed() and fresh.adventure_elapsed==0.0 and fresh.quests.claimed.is_empty() and fresh.in_town,"fresh run resets completion")
	fresh.free()
	print("SHADOWFALL_ENDING: ","PASS" if failures==0 else "FAIL"," failures=",failures," checks=",checks)
	quit(0 if failures==0 else 1)
