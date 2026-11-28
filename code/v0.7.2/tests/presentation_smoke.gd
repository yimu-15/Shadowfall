extends SceneTree

const NewScene = preload("res://scenes/polished_adventure.tscn")
const LegacyScene = preload("res://scenes/arsenal_adventure.tscn")
const World = preload("res://scripts/world/forest.gd")
const Player = preload("res://scripts/player/player.gd")
const Bank = preload("res://scripts/presentation/sound_bank.gd")
const Zh = preload("res://scripts/ui/zh_cn.gd")
var failures := 0
var checks := 0

func _initialize() -> void:
	call_deferred("_run")

func check(ok: bool, description: String) -> void:
	checks += 1
	if ok:
		print("PASS: ",description)
	else:
		failures += 1
		printerr("FAIL: ",description)

func freeze(world) -> void:
	world.smoke_mode = true
	world.set_physics_process(false)
	world.player.set_physics_process(false)

# Run the same real transactions and battle in two isolated scene instances.
# Compare snapshots and RNG state, never wall-clock timestamps or rendered pixels.
func scenario(world) -> Dictionary:
	freeze(world)
	var p = world.player
	var public_records: Array[Dictionary] = []
	var private_records: Array[Dictionary] = []
	world.gateway.enabled = true
	world.gateway.observation_event.connect(func(e): public_records.append({"action_id":e["action_id"],"action_type":e["action_type"],"payload":e["payload"]}))
	world.gateway.truth_record.connect(func(e): private_records.append({"action_id":e["action_id"],"true_outcome":e["true_outcome"],"state":e["state"]}))
	world.inventory.gold = 100
	p.global_position = World.MERCHANT
	var purchase: bool = world.try_interact() and world.try_buy(3)
	p.inventory_open = false
	var equip: bool = world.try_equip(0)
	p.global_position = World.TOWN_GATE
	var travel: bool = world.try_interact()
	p.global_position = Vector2(120,130)
	world.tick_exploration(0.0)
	var enemies := get_nodes_in_group(&"enemies")
	if enemies.size() != 4:
		return {"valid":false}
	for enemy in enemies:
		enemy.set_physics_process(false)
		enemy.global_position = Vector2(390,90)
	var target = enemies[0]
	p.global_position = Vector2(240,149)
	target.global_position = Vector2(266,149)
	p.crit_chance = 0.0
	var attack: bool = p.try_attack(Vector2.RIGHT)
	p.advance_action(0.10)
	var hit_hp: int = target.hp
	p.advance_action(0.26)
	var cast: bool = p.try_skill(0,Vector2.RIGHT)
	var kill_count: int = world.kills
	var collected: int = world.collect_nearby_loot()
	p.advance_action(1.0)
	var roll: bool = p.try_roll(Vector2.RIGHT)
	p.advance_action(0.22)
	var paired := public_records.size() == private_records.size()
	for i in range(mini(public_records.size(),private_records.size())):
		paired = paired and public_records[i]["action_id"] == private_records[i]["action_id"]
	return {"valid":purchase and equip and travel and attack and cast and roll,"hit_hp":hit_hp,"kills":kill_count,"collected":collected,"paired":paired,"state":world.state_snapshot(),"public":public_records,"private":private_records,"rng":[world.rng.state,world.loot_rng.state,p.combat_rng.state]}

func _run() -> void:
	var old = LegacyScene.instantiate()
	root.add_child(old)
	freeze(old)
	check(not old.presentation_mode and old.sound_bank == null and not old.player.polished,"legacy presentation opt-out")
	var initial: Dictionary = old.state_snapshot()
	var reference: Dictionary = scenario(old)
	check(reference.get("valid",false),"legacy comparison scenario commits")
	old.free()
	await process_frame
	var world = NewScene.instantiate()
	root.add_child(world)
	freeze(world)
	var p = world.player
	var bank = world.sound_bank
	check(world.presentation_mode and world.in_town and world.expanded_gear_mode,"new polished main scene")
	check(world.state_snapshot() == initial,"identical initial authoritative state")
	check(not world.gateway.enabled,"research remains disabled")
	check(p.polished and world.hud.polished and world.feedback.polished,"player HUD feedback presentation enabled")
	check(world.town_layout.polished and world.dungeon.polished,"town and dungeon art enabled")
	check(world.get_node("Ground").get_used_cells().size() == 2040,"tile map geometry unchanged")
	check(world.navigation.grid.region.size == Vector2i(120,68),"large navigation geometry unchanged")
	check(ProjectSettings.get_setting("display/window/stretch/mode") == "canvas_items","native-window canvas rendering configured")
	check(world.hud.texture_filter == CanvasItem.TEXTURE_FILTER_LINEAR,"HUD font filtering")
	check(Zh.FONT.has_char("暗".unicode_at(0)),"Chinese font fallback")
	check(InputMap.has_action(&"sound_mute") and InputMap.has_action(&"sound_down") and InputMap.has_action(&"sound_up"),"audio controls bound")
	check(is_instance_valid(bank) and bank.voices.size() == 8,"bounded eight-voice audio pool")
	check(Bank.CUES.size() == 16 and Bank.SKILL_CUES.size() == 6,"complete cue catalog")
	var loaded := true
	for id in Bank.CUES:
		var cue: AudioStream = Bank.CUES[id]
		loaded = loaded and cue is AudioStreamWAV and cue.get_length() > 0.0
	check(loaded,"all WAV effects load with positive duration")
	var count: int = bank.request_count
	check(not bank.play_cue("missing") and bank.request_count == count,"unknown sound rejected")
	check(bank.play_cue("swing") and bank.last_cue == "swing" and bank.request_count == count+1,"valid sound request accepted")
	bank.set_muted(true)
	count = bank.request_count
	check(not bank.play_cue("hit") and bank.request_count == count,"mute prevents cue playback")
	bank.set_muted(false)
	bank.set_volume_percent(-10)
	check(bank.volume_percent == 0 and not bank.play_cue("hit"),"volume lower clamp and silence")
	bank.set_volume_percent(120)
	check(bank.volume_percent == 100 and bank.play_cue("hit"),"volume upper clamp and restore")
	bank.set_volume_percent(65)
	check(is_equal_approx(bank.voices[0].volume_db,linear_to_db(0.65)),"volume applied to pool")
	check(world.state_snapshot() == initial and world.gateway.action_counter == 0,"audio controls do not mutate gameplay or research")
	count = bank.request_count
	check(not p.try_attack(Vector2.RIGHT) and bank.request_count == count,"rejected town attack silent")
	# Route every cue in the bank; headless does not assert audible output.
	for id in Bank.SKILL_CUES:
		bank.play_cue(id)
	check(bank.last_cue == "wave" and bank.request_count == count+6,"six skill cues routed")
	bank.stop_all()
	check(bank.voices.size()==8,"stop does not allocate voices")
	var actual: Dictionary = scenario(world)
	check(actual.get("valid",false),"polished comparison scenario commits")
	check(actual.get("hit_hp",-1)==12 and actual.get("kills",0)==1,"actual attack and nova damage unchanged")
	check(actual.get("collected",0)==1,"real auto pickup still commits")
	check(actual.get("paired",false),"paired action and truth IDs")
	check(actual.get("state",{}) == reference.get("state",{}),"authoritative snapshot equals legacy scenario")
	check(actual.get("rng",[]) == reference.get("rng",[]),"all three gameplay RNG states equal legacy")
	check(actual.get("public",[]) == reference.get("public",[]),"public action payloads equal legacy")
	check(actual.get("private",[]) == reference.get("private",[]),"private truth payloads equal legacy")
	check(bank.last_cue == "roll","accepted roll routed sound")
	var polished_enemies := true
	for enemy in get_nodes_in_group(&"enemies"):
		polished_enemies = polished_enemies and enemy.polished
	check(polished_enemies,"spawned enemies inherit presentation mode")
	check(world.get_node("Walls").get_child_count()==14,"forest physical wall count unchanged")
	await process_frame
	world.free()
	print("SHADOWFALL_PRESENTATION: ","PASS" if failures==0 else "FAIL"," failures=",failures," checks=",checks)
	quit(0 if failures==0 else 1)
