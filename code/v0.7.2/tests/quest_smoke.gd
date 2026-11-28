extends SceneTree

const World = preload("res://scripts/world/forest.gd")
const Book = preload("res://scripts/quests/quest_book.gd")
const Dungeon = preload("res://scripts/world/dungeon.gd")
const Scene = preload("res://scenes/story_adventure.tscn")
const Inventory = preload("res://scripts/inventory/inventory.gd")
const Stats = preload("res://scripts/core/player_stats.gd")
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

func close_log(world) -> void:
	world.player.inventory_open = false
	world.panel = World.PanelMode.BAG

func clear_group(world, key: String, index: int) -> int:
	var count := 0
	for enemy in world.actors.get_children():
		if enemy.is_in_group(&"enemies") and not enemy.is_queued_for_deletion() and int(enemy.get_meta(key,-1)) == index:
			enemy.set_physics_process(false)
			enemy.receive_hit(10000,world.player.global_position)
			count += 1
	return count

func _run() -> void:
	var book = Book.new()
	var bag = Inventory.new()
	var stats = Stats.new()
	var metrics := {"camps":0,"rooms":0,"kills":0,"visited":0,"gear":0}
	check(Book.DEFINITIONS.size()==6 and book.main_row()==0,"six quests and first main objective")
	check(book.status(0,metrics)=="available" and book.status(1,metrics)=="locked" and book.status(3,metrics)=="available","main prerequisites and independent side quests")
	check(not book.accept(-1,metrics) and not book.claim(6,metrics,bag,stats),"invalid quest rows rejected")
	check(not book.claim(0,metrics,bag,stats) and bag.gold==0,"unaccepted reward rejected")
	check(book.accept(0,metrics) and not book.accept(0,metrics),"acceptance once only")
	check(book.status(0,metrics)=="active" and not book.claim(0,metrics,bag,stats),"incomplete claim rejected")
	metrics["camps"]=2
	check(book.status(0,metrics)=="ready" and book.progress(0,metrics)==1,"objective clamps to target")
	check(book.claim(0,metrics,bag,stats) and bag.gold==20 and stats.exp==18,"exact gold and experience reward")
	check(not book.claim(0,metrics,bag,stats) and bag.gold==20 and stats.exp==18,"repeat reward cannot duplicate")
	check(book.main_row()==1 and book.accept(1,metrics) and book.status(1,metrics)=="ready","retroactive objective after prerequisite")
	check(book.claim(1,metrics,bag,stats) and bag.gold==55 and stats.level==2 and stats.exp==12,"reward experience uses normal level progression")
	check(Book.high_quality_gear("rusted_blade","leather_armor")==0 and Book.high_quality_gear("moonsteel_blade","")==1 and Book.high_quality_gear("","dawnplate")==1,"quality objective validates equipped gear")
	check(Book.high_quality_gear("health_potion","unknown")==0,"non-gear cannot satisfy objective")
	check(book.accept(5,metrics),"gear side quest accepted")
	metrics["gear"]=1
	check(book.status(5,metrics)=="ready","gear ready while equipped")
	metrics["gear"]=0
	check(book.status(5,metrics)=="active" and not book.claim(5,metrics,bag,stats),"unequip removes unclaimed eligibility")
	metrics["gear"]=1
	stats.hp=0
	check(not book.claim(5,metrics,bag,stats) and bag.gold==55,"dead player cannot claim")
	stats.hp=stats.max_hp
	check(book.claim(5,metrics,bag,stats),"gear reward committed")
	metrics["gear"]=0
	var snapshot: Dictionary = book.snapshot(metrics)
	check(snapshot["side_gear"]["status"]=="claimed" and snapshot["side_gear"]["progress"]==1,"claimed gear objective remains completed")
	snapshot["side_gear"]["status"]="active"
	check(book.status(5,metrics)=="claimed","quest snapshot independent")
	var world = Scene.instantiate()
	root.add_child(world)
	world.set_physics_process(false)
	world.player.set_physics_process(false)
	var player = world.player
	check(world.quest_mode and world.in_town and world.town_layout.show_elder and not world.gateway.enabled,"story starts with elder and private default")
	check(InputMap.has_action(&"quest_log"),"J action installed")
	world.gateway.enabled=true
	world.gateway.observation_event.connect(func(e): public_events.append(e))
	world.gateway.truth_record.connect(func(e): private_events.append(e))
	check(world.open_quest_log() and world.panel==World.PanelMode.QUESTS and not world.elder_available(),"remote journal opens read-only")
	check(not world.try_quest_action(0,"accept") and world.quests.accepted.is_empty(),"remote acceptance rejected")
	close_log(world)
	player.global_position=World.ELDER
	check(world.interaction_hint()=="E 与村庄长老对话" and world.try_interact(),"elder E opens quest dialogue")
	check(world.quest_row==0 and world.elder_available(),"elder opens current main quest")
	world.move_panel_selection(-1)
	check(world.quest_row==5,"quest selection wraps backwards")
	world.move_panel_selection(1)
	check(world.quest_row==0,"quest selection wraps forwards")
	check(not world.try_quest_action(1,"accept"),"locked main rejected at elder")
	check(world.try_quest_action(0,"accept") and world.try_quest_action(3,"accept") and world.try_quest_action(4,"accept") and world.try_quest_action(5,"accept"),"main and three side quests accepted")
	check(not world.try_quest_action(0,"claim"),"world incomplete claim rejected")
	check(not world.try_quest_action(-1,"accept"),"world invalid quest rejected")
	var gold_before: int = world.inventory.gold
	check(world.inventory.accept_loot("moonsteel_blade",0) and world.inventory.equip(0),"gear acquired and equipped")
	world._sync_gear()
	check(world.try_quest_action(5,"claim") and world.inventory.gold==gold_before+25 and world.inventory.weapon=="moonsteel_blade","gear reward leaves equipment intact")
	check(not world.try_quest_action(5,"claim") and world.inventory.gold==gold_before+25,"world reward cannot duplicate")
	close_log(world)
	check(not world.try_quest_action(0,"claim"),"closed panel rejects quest operation")
	player.global_position=World.TOWN_GATE
	check(world.try_interact() and not world.in_town,"travel forest with accepted quests")
	player.global_position=Vector2(120,130)
	world.tick_exploration(0.0)
	check(clear_group(world,"camp_id",0)==4 and world.quest_metrics()["camps"]==1 and world.quest_metrics()["kills"]==4,"actual combat updates quest metrics")
	check(world.quests.status(0,world.quest_metrics())=="ready" and world.quests.status(3,world.quest_metrics())=="active","main ready and hunt in progress")
	player.global_position=Vector2(570,150)
	world.tick_exploration(0.0)
	check(clear_group(world,"camp_id",1)==4 and world.quest_metrics()["camps"]==2,"two distinct camp completions")
	# Use the same discovery method as exploration ticks with actual valid cells.
	for y in range(1,4):
		for x in range(1,12):
			world.exploration.discover(Vector2(x*64+32,y*68+34))
	check(world.quest_metrics()["visited"]>=30 and world.quests.status(4,world.quest_metrics())=="ready","unique exploration supports survey objective")
	check(world.open_quest_log() and not world.try_quest_action(0,"claim"),"forest journal cannot issue reward")
	close_log(world)
	player.global_position=World.FOREST_GATE
	check(world.try_interact() and world.in_town,"return to elder from forest")
	player.global_position=World.ELDER
	check(world.try_interact() and world.try_quest_action(0,"claim"),"actual camp objective redeemed")
	check(world.try_quest_action(1,"accept") and world.quests.status(1,world.quest_metrics())=="ready","second main retroactive credit")
	check(world.try_quest_action(1,"claim") and world.try_quest_action(2,"accept"),"third main unlocked in order")
	check(world.try_quest_action(4,"claim"),"survey reward redeemed")
	close_log(world)
	player.global_position=World.TOWN_GATE
	check(world.try_interact(),"reenter forest")
	player.global_position=Dungeon.FOREST_ENTRY
	check(world.try_interact() and world.in_dungeon,"enter dungeon with active main")
	for i in range(3):
		player.global_position=Dungeon.CENTERS[i]+Vector2(-100,0)
		world.tick_dungeon(0.0)
		check(clear_group(world,"dungeon_room",i)==4,"actual dungeon room %d cleared"%(i+1))
	check(world.quests.status(2,world.quest_metrics())=="ready" and world.quests.status(3,world.quest_metrics())=="ready","dungeon and hunt objectives ready")
	player.global_position=Dungeon.EXIT
	check(world.try_interact() and not world.in_dungeon,"return from dungeon")
	player.global_position=World.FOREST_GATE
	check(world.try_interact() and world.in_town,"return to town with progress")
	player.global_position=World.ELDER
	check(world.try_interact(),"final report dialogue")
	gold_before=world.inventory.gold
	check(world.try_quest_action(2,"claim") and world.try_quest_action(3,"claim") and world.inventory.gold==gold_before+125,"final main and hunt rewards exact")
	check(world.quests.main_row()==-1 and world.quests.claimed.size()==6,"all six quests completed")
	check(not world.try_quest_action(2,"claim") and world.inventory.gold==gold_before+125,"final reward cannot repeat")
	var paired := public_events.size()==private_events.size()
	for i in range(public_events.size()):
		if i>=private_events.size():
			paired=false
			break
		paired=paired and public_events[i]["action_id"]==private_events[i]["action_id"] and not public_events[i].has("state") and not public_events[i].has("true_outcome")
	check(paired,"all quest and travel events paired without truth leakage")
	var last_public: Dictionary = public_events[-1]
	var last_private: Dictionary = private_events[-1]
	check(last_public["action_type"]=="quest_claim" and last_public["payload"].size()==1 and last_public["payload"]["quest_id"]=="main_break_seal" and not last_private["true_outcome"] and last_private["state"]["quest_gold_delta"]==0 and last_private["state"]["quest_reward_xp"]==0,"public request and rejected reward truth separate")
	check(world.state_snapshot()["quests"]["main_break_seal"]["status"]=="claimed","quest state in private snapshot")
	check(Zh.FONT.get_string_size("W/S或↑↓选择  Enter接受/交付  J/B/E关闭",HORIZONTAL_ALIGNMENT_LEFT,-1,10).x<=392,"journal controls fit")
	world.free()
	var fresh = Scene.instantiate()
	root.add_child(fresh)
	check(fresh.in_town and fresh.quests.accepted.is_empty() and fresh.quests.claimed.is_empty(),"new run resets quests")
	fresh.free()
	print("SHADOWFALL_QUESTS: ","PASS" if failures==0 else "FAIL"," failures=",failures," checks=",checks)
	quit(0 if failures==0 else 1)
