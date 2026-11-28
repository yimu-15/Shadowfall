extends SceneTree
const Scene = preload("res://scenes/save_adventure.tscn")
const Menu = preload("res://scenes/main_menu.tscn")
const Legacy = preload("res://scenes/ending_adventure.tscn")
const Store = preload("res://scripts/save/save_store.gd")
const Codec = preload("res://scripts/save/checkpoint.gd")
const Difficulty = preload("res://scripts/core/difficulty.gd")
const DisplayOptions = preload("res://scripts/presentation/display_settings.gd")
const Meter = preload("res://scripts/presentation/perf_meter.gd")
const World = preload("res://scripts/world/forest.gd")
var checks := 0
var failures := 0
var path: String
var prefs: String

func _initialize() -> void:
	call_deferred("_run")

func check(ok: bool, title: String) -> void:
	checks += 1
	if ok: print("PASS: ",title)
	else:
		failures += 1
		printerr("FAIL: ",title)

func fresh():
	var w = Scene.instantiate()
	w.smoke_mode = true
	w.save_path = path
	w.settings_path = prefs
	root.add_child(w)
	w.set_physics_process(false)
	w.player.set_physics_process(false)
	return w

func _run() -> void:
	path = "user://sf_release_%d.json" % OS.get_process_id()
	prefs = path+".settings"
	check(Menu.can_instantiate(),"main menu compiles")
	check(ProjectSettings.get_setting("application/config/version")=="0.3.0","release version")
	check(Difficulty.valid("easy") and Difficulty.valid("normal") and Difficulty.valid("hard") and not Difficulty.valid("invalid"),"difficulty catalog")
	check(Difficulty.incoming(20,"easy")==14,"easy multiplier")
	check(Difficulty.incoming(20,"normal")==20,"normal multiplier unchanged")
	check(Difficulty.incoming(20,"hard")==26,"hard multiplier")
	check(Difficulty.incoming(1,"easy")==1 and Difficulty.incoming(0,"hard")==0,"positive hit minimum and zero rejection")
	check(Difficulty.incoming(10,"invalid")==10,"invalid difficulty fallback")
	var old = Legacy.instantiate()
	root.add_child(old)
	check(old.player.difficulty_id=="normal" and not old.state_snapshot().has("difficulty"),"legacy world remains normal and schema unchanged")
	old.free()
	Store.new_difficulty = "hard"
	var w = fresh()
	check(w.player.difficulty_id=="hard" and Store.new_difficulty=="normal","new difficulty consumed once")
	check(w.state_snapshot()["difficulty"]=="hard","private truth identifies difficulty")
	check(InputMap.has_action(&"perf_sample"),"F9 diagnostic action")
	check(w.checkpoint_for_reload().is_empty(),"no checkpoint reload safely rejected")
	check(w.can_save() and w.save_checkpoint(),"hard checkpoint saved")
	var data: Dictionary = w.checkpoint_for_reload()
	check(data.get("difficulty")=="hard","difficulty in persisted checkpoint")
	var invalid: Dictionary = data.duplicate(true)
	invalid["difficulty"] = "broken"
	check(not Codec.valid(invalid),"unknown persisted difficulty rejected")
	var legacy: Dictionary = data.duplicate(true)
	legacy.erase("difficulty")
	check(Codec.valid(legacy),"v0.2.8 checkpoint accepted")
	w.free()
	Store.pending = legacy
	Store.new_difficulty = "easy"
	w = fresh()
	check(w.player.difficulty_id=="normal","old save defaults normal rather than menu selection")
	w.free()
	Store.pending = data
	w = fresh()
	check(w.player.difficulty_id=="hard","continue restores saved difficulty")
	check(w.player.stats.hp==100 and not w.player.receive_hit(20,Vector2.ZERO),"safe town damage unchanged")
	w.player.global_position = World.TOWN_GATE
	check(w.try_interact(),"enter forest for real damage checks")
	w.player.stats.defense = 4
	for id in Difficulty.IDS:
		w.player.difficulty_id = id
		w.player.stats.hp = 100
		w.player.immune_timer = 0.0
		var expected: int = Difficulty.incoming(20,id)-4
		check(w.player.receive_hit(20,Vector2.ZERO) and w.player.stats.hp==100-expected,"real hit then armor "+id)
	w.player.difficulty_id = "hard"
	w.player.immune_timer = 0.0
	w.player.stats.hp = 100
	check(w.player.receive_hit(1000,Vector2.ZERO) and w.ended and not w.player.alive,"actual lethal hit")
	check(not w.can_save() and not w.save_checkpoint(),"dead player cannot save")
	w._open_pause()
	check(paused and w.continue_button.disabled and not w.reload_button.disabled,"death menu enables checkpoint only")
	w._close_pause()
	check(paused and w.paused_menu,"dead player cannot resume")
	w._reload_checkpoint()
	check(w.reload_confirm and Store.pending.is_empty() and paused,"first reload click requests confirmation")
	check(w.checkpoint_for_reload()["player"]["player_hp"]==100,"death preserves last living checkpoint")
	w.gateway.enabled = true
	check(w.checkpoint_for_reload().is_empty(),"research blocks player checkpoint reload")
	paused = false
	w.free()
	Store.pending = data
	w = fresh()
	check(w.player.alive and w.in_town and not w.ended and w.player.stats.hp==100,"fresh scene checkpoint reconstruction")
	check(Store.valid_settings({"volume":42,"muted":true}),"old settings remain compatible")
	check(Store.write(prefs,"settings",{"volume":42,"muted":true},Store.valid_settings),"legacy settings write")
	var settings := Store.settings(prefs)
	check(settings["volume"]==42 and settings["muted"] and not settings["fullscreen"] and settings["resolution"]=="960x540","settings migrated with display defaults")
	settings["resolution"]="1280x720"
	settings["fullscreen"]=true
	check(Store.write(prefs,"settings",settings,Store.valid_settings),"display settings persisted")
	check(Store.settings(prefs)==settings,"display settings round trip")
	var bad := settings.duplicate(true)
	bad["resolution"]="garbage"
	check(not Store.valid_settings(bad),"bad resolution rejected")
	bad=settings.duplicate(true)
	bad["fullscreen"]=1
	check(not Store.valid_settings(bad),"bad fullscreen type rejected")
	check(DisplayOptions.requested_size("1600x900")==Vector2i(1600,900),"window size mapping")
	check(DisplayOptions.requested_size("garbage")==Vector2i(960,540),"window size fallback")
	DisplayOptions.apply(settings)
	check(w.meter != null and not w.meter.active,"meter idle by default")
	var perf := Meter.summarize([10.0,20.0,30.0,40.0])
	check(perf["frames"]==4 and perf["mean_ms"]==25.0 and perf["fps"]==40.0,"frame arithmetic")
	check(perf["p50_ms"]==20.0 and perf["p95_ms"]==40.0 and perf["p99_ms"]==40.0 and perf["max_ms"]==40.0,"nearest rank percentiles")
	check(Meter.summarize([]).is_empty() and Meter.summarize([0.0]).is_empty(),"empty diagnostic rejected")
	var before: Dictionary = w.state_snapshot()
	var rng: Array = Codec.capture(w)["rng"]
	w.meter.start("town")
	check(w.meter.active and w.meter.samples.is_empty(),"diagnostic starts")
	w._open_pause()
	check(not w.meter.active and paused,"pause cancels diagnostic")
	w._close_pause()
	check(not paused and w.state_snapshot()==before and Codec.capture(w)["rng"]==rng,"diagnostics preserve state and RNG")
	w.free()
	for file in [path,prefs]:
		for suffix in ["",".bak",".tmp"]:
			if FileAccess.file_exists(file+suffix): DirAccess.remove_absolute(ProjectSettings.globalize_path(file+suffix))
	print("SHADOWFALL_RELEASE: ","PASS" if failures==0 else "FAIL"," failures=",failures," checks=",checks)
	quit(0 if failures==0 else 1)
