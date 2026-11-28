extends SceneTree
# Explicit opt-in only: run with --script, never from the production main menu.
const WorldScene = preload("res://scenes/ending_adventure.tscn")
const World = preload("res://scripts/world/forest.gd")
const Pair = preload("res://tools/research/record_pair.gd")
const SIZE := Vector2i(960,540)
const STEP := 1.0/60.0
const SCHEMA := "sf-pilot-1"
var run_dir: String = ""
var public_rows: Array[Dictionary] = []
var private_rows: Array[Dictionary] = []
var used_ids: Dictionary = {}

func _initialize() -> void:
	call_deferred("_run")

func fail(reason: String) -> void:
	printerr("SF_CAPTURE_FAIL: ",reason)
	quit(1)

func opaque_id() -> String:
	var id: String = Crypto.new().generate_random_bytes(16).hex_encode()
	if id.length()!=32 or used_ids.has(id):
		return ""
	used_ids[id]=true
	return id

func write_rows(path: String, rows: Array) -> bool:
	var file: FileAccess = FileAccess.open(path,FileAccess.WRITE)
	if file==null:
		return false
	for row in rows:
		file.store_line(JSON.stringify(row))
	file.flush()
	var ok: bool = file.get_error()==OK
	file.close()
	return ok

func redraw_tree(node: Node) -> void:
	if node is CanvasItem:
		node.queue_redraw()
	for child in node.get_children():
		redraw_tree(child)

func capture(w: Node, relative: String) -> Dictionary:
	redraw_tree(w)
	# The simulation is paused; the renderer still draws the queued CanvasItems.
	await process_frame
	await RenderingServer.frame_post_draw
	var tick: int = Engine.get_physics_frames()
	var ms: int = Time.get_ticks_msec()
	var img: Image = root.get_texture().get_image()
	if img==null or img.is_empty() or img.get_size()!=SIZE:
		return {}
	img.convert(Image.FORMAT_RGB8)
	var path: String = run_dir.path_join("public").path_join(relative)
	if img.save_png(path)!=OK:
		return {}
	return {"path":relative,"width":img.get_width(),"height":img.get_height(),"rgb_sha256":Pair.rgb_hash(img),"png_sha256":FileAccess.get_sha256(path),"observed_tick":tick,"capture_ms":ms}

func enemy_state(w) -> Array[Dictionary]:
	var rows: Array[Dictionary] = []
	for actor in w.actors.get_children():
		if actor.is_in_group(&"enemies") and not actor.is_queued_for_deletion():
			rows.append({"id":actor.enemy_id,"hp":actor.hp,"x":actor.global_position.x,"y":actor.global_position.y})
	return rows

func trial(kind: String, positive: bool) -> bool:
	var w = WorldScene.instantiate()
	w.smoke_mode=true
	root.add_child(w)
	w.feedback.shake_enabled=false
	w.sound_bank.set_muted(true)
	# Setup is deliberately outside the event window, never a labelled action.
	if kind=="buy":
		w.inventory.gold=40 if positive else 0
		w.player.global_position=World.MERCHANT
		if not w.try_interact():
			w.free()
			return false
	elif kind=="equip":
		w.player.inventory_open=true
		if positive and not w.inventory.accept_loot("rusted_blade",0):
			w.free()
			return false
	elif kind=="attack":
		w.player.global_position=World.TOWN_GATE
		if not w.try_interact():
			w.free()
			return false
		w.player.global_position=Vector2(120,130)
		w.tick_exploration(0.0)
		var enemies: Array[Node] = get_nodes_in_group(&"enemies")
		if enemies.size()!=4:
			w.free()
			return false
		var target = enemies[0]
		var at: Vector2 = target.global_position-Vector2(28,0) if positive else Vector2(72,149)
		if not w.navigation.center_clear(at,8.0):
			w.free()
			return false
		w.player.global_position=at
	w.update_exploration_camera()
	var camera: Camera2D = w.get_node("WorldCamera")
	camera.make_current()
	camera.force_update_scroll()
	var id: String = opaque_id()
	if id.is_empty() or DirAccess.make_dir_recursive_absolute(run_dir.path_join("public/frames").path_join(id))!=OK:
		w.free()
		return false
	var recorder = Pair.new()
	w.gateway.observation_event.connect(recorder.on_request)
	w.gateway.truth_record.connect(recorder.on_truth)
	w.gateway.enabled=true
	var pre: Dictionary = await capture(w,"frames/%s/pre.png" % id)
	if pre.is_empty():
		w.free()
		return false
	var before: Dictionary = w.state_snapshot()
	var enemies_before: Array[Dictionary] = enemy_state(w)
	var begin_ms: int = Time.get_ticks_msec()
	var steps: int = 0
	var result: bool = false
	match kind:
		"buy": result=w.try_buy(0)
		"equip": result=w.try_equip(0)
		"attack":
			if not w.player.try_attack(Vector2.RIGHT):
				w.free()
				return false
			for i in range(6):
				w.player.advance_action(STEP)
				steps+=1
			result=recorder.valid() and bool(recorder.truths[0]["true_outcome"])
	if not recorder.valid() or bool(recorder.truths[0]["true_outcome"])!=positive or result!=positive:
		w.free()
		return false
	var post: Dictionary = await capture(w,"frames/%s/post.png" % id)
	if post.is_empty():
		w.free()
		return false
	var request: Dictionary = recorder.requests[0]
	var truth: Dictionary = recorder.truths[0]
	if int(pre["capture_ms"])>begin_ms or begin_ms>int(request["timestamp_ms"]) or int(request["timestamp_ms"])>int(truth["timestamp_ms"]) or int(truth["timestamp_ms"])>int(post["capture_ms"]):
		w.free()
		return false
	public_rows.append({"sample_id":id,"action":Pair.public_action(request),"frames":[pre["path"],post["path"]]})
	private_rows.append({"sample_id":id,"fixture":kind,"expected":positive,"request":request,"truth":truth,"before":before,"after":w.state_snapshot(),"enemies_before":enemies_before,"enemies_after":enemy_state(w),"manual_steps":steps,"capture":[pre,post],"rng_states":[str(w.rng.state),str(w.loot_rng.state),str(w.player.combat_rng.state)]})
	w.gateway.enabled=false
	w.free()
	await process_frame
	return true

func _run() -> void:
	if DisplayServer.get_name()=="headless":
		fail("Real rendered frames required; do not use --headless.")
		return
	root.mode=Window.MODE_WINDOWED
	root.size=SIZE
	paused=true
	var run_id: String = opaque_id()
	if run_id.is_empty():
		fail("random ID generation")
		return
	run_dir=ProjectSettings.globalize_path("res://data/research/pilot_"+run_id)
	if DirAccess.dir_exists_absolute(run_dir):
		fail("existing run; refusing overwrite")
		return
	for sub in ["public/frames","private"]:
		if DirAccess.make_dir_recursive_absolute(run_dir.path_join(sub))!=OK:
			fail("cannot create run directory")
			return
	for kind in ["buy","equip","attack"]:
		for positive in [true,false]:
			var ok: bool = await trial(kind,positive)
			if not ok:
				fail("fixture or capture failed: "+kind+"; incomplete run not valid")
				return
	public_rows.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return str(a["sample_id"]) < str(b["sample_id"]))
	var metadata: Dictionary = {"baseline_git_commit_supplied":OS.get_environment("SF_BASELINE_COMMIT"),"schema":SCHEMA,"game_version":ProjectSettings.get_setting("application/config/version"),"engine":Engine.get_version_info(),"renderer":RenderingServer.get_current_rendering_method(),"gpu":RenderingServer.get_video_adapter_name(),"width":SIZE.x,"height":SIZE.y,"gameplay_seeds":[World.RUN_SEED,World.LOOT_SEED,World.COMBAT_SEED],"fixture":"ending_adventure","mode":"paused_manual_transaction","physics_hz":Engine.physics_ticks_per_second,"camera_shake":false,"fault_injection":false,"count":public_rows.size()}
	if not write_rows(run_dir.path_join("public/observations.jsonl"),public_rows) or not write_rows(run_dir.path_join("private/truth.jsonl"),private_rows) or not write_rows(run_dir.path_join("private/run.jsonl"),[metadata]):
		fail("manifest write failed")
		return
	var marker: FileAccess = FileAccess.open(run_dir.path_join("COMPLETE"),FileAccess.WRITE)
	if marker==null:
		fail("completion marker failed")
		return
	marker.store_line(SCHEMA)
	marker.close()
	print("SF_CAPTURE: PASS samples=6 frames=12 path=",run_dir)
	quit(0)
