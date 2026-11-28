extends SceneTree
const Scene = preload("res://scenes/save_adventure.tscn")
const Legacy = preload("res://scenes/ending_adventure.tscn")
const Store = preload("res://scripts/save/save_store.gd")
const Codec = preload("res://scripts/save/checkpoint.gd")
const World = preload("res://scripts/world/forest.gd")
const Dungeon = preload("res://scripts/world/dungeon.gd")
const Book = preload("res://scripts/quests/quest_book.gd")
const FINAL := Book.FINAL_ROW
var checks := 0
var failures := 0
var path: String
var settings: String

func _initialize() -> void:
	call_deferred("_run")

func check(ok: bool, title: String) -> void:
	checks+=1
	if ok: print("PASS: ",title)
	else:
		failures+=1
		printerr("FAIL: ",title)

func fresh():
	var w = Scene.instantiate()
	w.smoke_mode = true
	w.save_path = path
	w.settings_path = settings
	root.add_child(w)
	w.set_physics_process(false)
	w.player.set_physics_process(false)
	return w

func travel(w, at: Vector2) -> bool:
	w.player.global_position = at
	return w.try_interact()

func close_panel(w) -> void:
	w.player.inventory_open = false
	w.panel = World.PanelMode.BAG

func clear_group(key: String, id: int) -> int:
	var n := 0
	for e in get_nodes_in_group(&"enemies"):
		if not e.is_queued_for_deletion() and int(e.get_meta(key,-1))==id and e.receive_hit(10000,e.global_position): n+=1
	return n

func reload_saved(w):
	var result := Store.read(path,"checkpoint",Codec.valid)
	w.free()
	Store.pending = result.get("data",{})
	return fresh()

func corrupt(file_path: String) -> void:
	var file := FileAccess.open(file_path,FileAccess.WRITE)
	file.store_string("{truncated")
	file.close()

func _run() -> void:
	# Unique disposable test files; never touch the real player save.
	path = "user://sf_test_%d_save.json" % OS.get_process_id()
	settings = path+".settings"
	var old = Legacy.instantiate()
	root.add_child(old)
	check(not old.has_method("save_checkpoint"),"legacy ending scene unaffected")
	old.free()
	var w = fresh()
	check(w.in_town and w.can_save() and not w.gateway.enabled,"safe checkpoint adventure")
	check(InputMap.has_action(&"checkpoint_save") and InputMap.has_action(&"pause_menu"),"new key bindings")
	check(Store.read(path,"checkpoint",Codec.valid).is_empty(),"missing save safely rejected")
	check(Codec.valid(Codec.capture(w)),"initial schema valid")
	check(w.save_checkpoint(),"initial checkpoint writes")
	check(FileAccess.file_exists(path),"primary exists")
	check(Store.read(path,"checkpoint",Codec.valid)["data"]["bag"]["gold"]==0,"read verified primary")
	w.inventory.gold=123
	w.inventory.accept_loot("health_potion",0)
	w.inventory.accept_loot("health_potion",0)
	w.inventory.weapon="sunforged_blade"
	w._sync_gear()
	w.player.stats.grant_exp(60)
	w.player.stats.hp-=7
	w.player.stats.mp=31.5
	w.player.stats.stamina=71.25
	w.player.progress.unlocked[5]=true
	w.player.progress.damage_rank[5]=2
	w.player.progress.range_rank[5]=1
	w.player.selected_skill=5
	w.player.skill_cooldowns[5]=0.25
	w.advance_adventure_clock(37.5)
	check(w.save_checkpoint(),"second save rotates verified primary")
	check(FileAccess.file_exists(path+".bak"),"backup exists")
	var bad := Codec.capture(w)
	bad["bag"]["inventory_quantities"][0]=6
	check(not Codec.valid(bad) and not Store.write(path,"checkpoint",bad,Codec.valid),"invalid stack rejected before write")
	bad=Codec.capture(w)
	bad["skills"]["skill_damage_rank"][2]=1
	check(not Codec.valid(bad),"locked skill upgrade rejected")
	bad=Codec.capture(w)
	bad["claimed"]=["main_dawn"]
	check(not Codec.valid(bad),"inconsistent quest rejected")
	bad=Codec.capture(w)
	bad["rng"][0]="9223372036854775808"
	check(not Codec.valid(bad),"out of range RNG rejected")
	check(Store.read(path,"checkpoint",Codec.valid)["data"]["bag"]["gold"]==123,"rejected write preserves primary")
	corrupt(path)
	var backup := Store.read(path,"checkpoint",Codec.valid)
	check(backup.get("backup",false) and backup["data"]["bag"]["gold"]==0,"corrupt primary falls back to last good backup")
	check(w.save_checkpoint(),"corrupt primary can be replaced")
	check(Store.read_one(path+".bak","checkpoint")["bag"]["gold"]==0,"corrupt primary never replaces good backup")
	var tamper := FileAccess.open(path,FileAccess.WRITE)
	tamper.store_string(JSON.stringify({"version":1,"kind":"checkpoint","payload":"{}","sha256":"wrong"}))
	tamper.close()
	check(Store.read_one(path,"checkpoint").is_empty(),"checksum mismatch rejected")
	check(w.save_checkpoint(),"restore valid primary after checksum rejection")
	check(Store.write(settings,"settings",{"volume":42,"muted":true},Store.valid_settings),"settings written separately")
	check(not Store.write(settings,"settings",{"volume":101,"muted":true},Store.valid_settings),"invalid volume rejected")
	var rng_before: Array = Codec.capture(w)["rng"]
	w=reload_saved(w)
	check(w.inventory.gold==123 and w.inventory.quantity(0)==2,"gold and stack restored")
	check(w.inventory.weapon=="sunforged_blade" and w.player.stats.equipment_attack==16,"equipped gear and derived attack restored")
	check(w.player.stats.level==2 and w.player.stats.exp==24 and w.player.stats.hp==108,"level experience and HP restored")
	check(w.player.stats.mp==31.5 and w.player.stats.stamina==71.25,"resource values restored")
	check(w.player.progress.unlocked[5] and w.player.progress.damage_rank[5]==2 and w.player.progress.range_rank[5]==1,"skill unlock and ranks restored")
	check(w.player.selected_skill==5 and w.player.skill_cooldowns[5]==0.25,"skill selection and cooldown restored")
	check(Codec.capture(w)["rng"]==rng_before and w.adventure_elapsed==37.5,"RNG and clock restored exactly")
	check(w.sound_bank.volume_percent==42 and w.sound_bank.muted,"audio settings loaded")
	check(travel(w,World.ELDER) and w.try_quest_action(0,"accept"),"accept first main")
	close_panel(w)
	check(travel(w,World.TOWN_GATE) and not w.can_save() and not w.save_checkpoint(),"unsafe forest save rejected")
	for i in range(2):
		w.player.global_position=Vector2(120,130) if i==0 else Vector2(570,150)
		w.tick_exploration(0.0)
		check(clear_group("camp_id",i)==4,"actual forest clear %d"%i)
	w.player.global_position=w.exploration.chest_at(0)
	check(w.try_open_chest(0),"first chest opened before save")
	w.player.global_position=Vector2(245,365)
	w.tick_exploration(0.0)
	var forest_id := -1
	for e in get_nodes_in_group(&"enemies"):
		if not e.is_queued_for_deletion() and int(e.get_meta("camp_id",-1))==2:
			e.receive_hit(1,e.global_position)
			forest_id=e.enemy_id
			break
	check(forest_id>0,"partially damaged living forest enemy")
	check(travel(w,World.FOREST_GATE) and travel(w,World.ELDER),"return to elder")
	check(w.try_quest_action(0,"claim") and w.try_quest_action(1,"accept") and w.try_quest_action(1,"claim") and w.try_quest_action(2,"accept"),"main rewards actually claimed")
	close_panel(w)
	check(travel(w,World.TOWN_GATE) and travel(w,Dungeon.FOREST_ENTRY),"enter unlocked dungeon")
	w.player.global_position=Dungeon.CENTERS[0]
	w.tick_dungeon(0.0)
	check(clear_group("dungeon_room",0)==4,"first room cleared")
	w.player.global_position=w.dungeon.chest_at(0)
	check(w.try_dungeon_chest(0),"dungeon chest opened")
	w.player.global_position=Dungeon.CENTERS[1]
	w.tick_dungeon(0.0)
	check(w.dungeon.rooms[1]["remaining"]==4,"second room active")
	check(travel(w,Dungeon.EXIT) and travel(w,World.FOREST_GATE),"return to safe checkpoint")
	var pre := Codec.capture(w)
	check(Codec.valid(pre) and w.save_checkpoint(),"multi region checkpoint saved")
	w=reload_saved(w)
	check(w.exploration.visited.size()==pre["visited"].size() and w.exploration.camps[0]["opened"],"exploration and chest restored")
	check(w.quests.claimed.has("main_first_camp") and w.quests.claimed.has("main_dungeon_access"),"claimed quest flags restored")
	check(w.dungeon_built and w.dungeon.rooms[0]["opened"] and w.dungeon.rooms[1]["remaining"]==4,"dungeon checkpoint restored")
	check(w.dungeon_gates[0]==null and is_instance_valid(w.dungeon_gates[1]),"physical gate reconstruction")
	check(w.parked_enemies.size()==4 and w.dungeon_parked_enemies.size()==4,"living enemy counts restored")
	var found := false
	for e in w.parked_enemies:
		if e.enemy_id==forest_id: found=e.hp==e.max_hp-1
	check(found,"enemy identity and remaining HP restored")
	check(Codec.capture_loot(w.forest_loot).size()==pre["forest_loot"].size() and Codec.capture_loot(w.dungeon_loot).size()==pre["dungeon_loot"].size(),"unclaimed region loot restored")
	check(travel(w,World.ELDER) and not w.try_quest_action(0,"claim"),"already claimed quest cannot duplicate after reload")
	close_panel(w)
	check(travel(w,World.TOWN_GATE),"resume forest")
	w.player.global_position=w.exploration.chest_at(0)
	check(not w.try_open_chest(0),"forest chest cannot duplicate after reload")
	check(travel(w,Dungeon.FOREST_ENTRY),"resume dungeon")
	w.player.global_position=w.dungeon.chest_at(0)
	check(not w.try_dungeon_chest(0),"dungeon chest cannot duplicate after reload")
	check(w.navigation.walk_clear(Vector2(300,270),Vector2(340,270)) and not w.navigation.walk_clear(Vector2(620,270),Vector2(660,270)),"navigation matches restored gates")
	check(clear_group("dungeon_room",1)==4,"restore room can clear normally")
	w.player.global_position=Dungeon.CENTERS[2]
	w.tick_dungeon(0.0)
	check(clear_group("dungeon_room",2)==4 and travel(w,Dungeon.BOSS_GATE),"boss activated after remaining rooms")
	var boss = w.boss_actor
	check(boss.receive_hit(10000,boss.global_position) and boss.hp==420,"boss phase two")
	boss._physics_process(0.9)
	check(boss.receive_hit(10000,boss.global_position) and boss.hp==210,"boss phase three and guards")
	check(travel(w,Dungeon.EXIT) and travel(w,World.FOREST_GATE) and w.save_checkpoint(),"save mid boss from town")
	w=reload_saved(w)
	check(w.boss_started and not w.boss_defeated and w.boss_summoned and w.boss_actor.hp==210 and w.boss_actor.stage==3,"boss stage and HP restored")
	check(w.dungeon_parked_enemies.size()==3,"two summoned guards restored once")
	check(travel(w,World.TOWN_GATE) and travel(w,Dungeon.FOREST_ENTRY),"resume live boss encounter")
	boss=w.boss_actor
	boss._physics_process(0.9)
	check(boss.receive_hit(10000,boss.global_position) and w.boss_defeated,"restored boss victory commits")
	check(travel(w,Dungeon.EXIT) and travel(w,World.FOREST_GATE) and travel(w,World.ELDER),"return for final claim")
	check(w.try_quest_action(2,"claim") and w.try_quest_action(FINAL,"accept") and w.try_quest_action(FINAL,"claim"),"final quest actually completed")
	var summary: Dictionary = w.completion_snapshot()
	check(w.save_checkpoint(),"completion save succeeds even with ending open")
	w=reload_saved(w)
	check(w.story_completed() and w.completion_snapshot()==summary,"frozen completion restored")
	check(w.boss_defeated and w.boss_reward_drop_id>0 and not is_instance_valid(w.boss_actor),"defeated boss not reconstructed")
	check(w.try_open_ending() and w.close_ending(),"ending replay after reload")
	check(travel(w,World.ELDER) and not w.try_quest_action(FINAL,"claim"),"final reward cannot duplicate")
	close_panel(w)
	w.smoke_mode=false
	w.inventory.gold+=1
	check(travel(w,World.TOWN_GATE) and travel(w,World.FOREST_GATE),"automatic return checkpoint trigger")
	check(Store.read(path,"checkpoint",Codec.valid)["data"]["bag"]["gold"]==w.inventory.gold,"return to town automatically writes latest gold")
	w.inventory.gold+=2
	w.player.stats.hp-=1
	check(travel(w,World.REST),"rest commits and triggers auto checkpoint")
	check(Store.read(path,"checkpoint",Codec.valid)["data"]["player"]["player_hp"]==w.player.stats.max_hp,"auto checkpoint after rest uses healed state")
	w.smoke_mode=true
	w.gateway.enabled=true
	check(not w.save_checkpoint(),"research mode cannot write player save")
	w.gateway.enabled=false
	w._open_pause()
	check(paused and w.paused_menu,"pause freezes tree")
	w._close_pause()
	check(not paused and not w.paused_menu,"resume unpauses tree")
	w.free()
	for file in [path,settings]:
		for suffix in ["",".bak",".tmp"]:
			if FileAccess.file_exists(file+suffix): DirAccess.remove_absolute(ProjectSettings.globalize_path(file+suffix))
	print("SHADOWFALL_SAVE: ","PASS" if failures==0 else "FAIL"," failures=",failures," checks=",checks)
	quit(0 if failures==0 else 1)
