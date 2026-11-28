extends "res://tools/research_capture.gd"
# Inherit the previously accepted viewport/event helpers; run a new independent protocol.
const FaultLayer = preload("res://tools/research/fault_layer.gd")
const FAULT_SCHEMA: String = "sf-fault-pilot-1"

func rng_snapshot(w) -> Array[String]:
	return [str(w.rng.state),str(w.loot_rng.state),str(w.player.combat_rng.state)]

func clean_reference(w: Node, id: String) -> Dictionary:
	redraw_tree(w)
	await process_frame
	await RenderingServer.frame_post_draw
	var tick: int = Engine.get_physics_frames()
	var ms: int = Time.get_ticks_msec()
	var img: Image = root.get_texture().get_image()
	if img == null or img.is_empty() or img.get_size() != SIZE:
		return {}
	img.convert(Image.FORMAT_RGB8)
	var rel: String = "reference/%s.png" % id
	var path: String = run_dir.path_join("private").path_join(rel)
	if img.save_png(path) != OK:
		return {}
	return {"path":rel,"width":SIZE.x,"height":SIZE.y,"rgb_sha256":Pair.rgb_hash(img),"png_sha256":FileAccess.get_sha256(path),"observed_tick":tick,"capture_ms":ms}

func fault_trial(mode: String, positive: bool) -> bool:
	var w = WorldScene.instantiate()
	w.smoke_mode = true
	root.add_child(w)
	w.feedback.shake_enabled = false
	w.sound_bank.set_muted(true)
	w.inventory.gold = 40 if positive else 0
	w.player.global_position = World.MERCHANT
	if not w.try_interact():
		w.free()
		return false
	w.update_exploration_camera()
	var camera: Camera2D = w.get_node("WorldCamera")
	camera.make_current()
	camera.force_update_scroll()
	var id: String = opaque_id()
	if id.is_empty() or DirAccess.make_dir_recursive_absolute(run_dir.path_join("public/frames").path_join(id)) != OK:
		w.free()
		return false
	var recorder = Pair.new()
	w.gateway.observation_event.connect(recorder.on_request)
	w.gateway.truth_record.connect(recorder.on_truth)
	w.gateway.enabled = true
	var pre: Dictionary = await capture(w,"frames/%s/pre.png" % id)
	if pre.is_empty():
		w.free()
		return false
	var before: Dictionary = w.state_snapshot()
	var rng_before: Array[String] = rng_snapshot(w)
	var result: bool = w.try_buy(0)
	if not recorder.valid() or result != positive or bool(recorder.truths[0]["true_outcome"]) != result:
		w.free()
		return false
	var committed: Dictionary = w.state_snapshot()
	var rng_committed: Array[String] = rng_snapshot(w)
	var clean: Dictionary = await clean_reference(w,id)
	if clean.is_empty():
		w.free()
		return false
	var layer: CanvasLayer = CanvasLayer.new()
	layer.layer = 100
	w.add_child(layer)
	var fault = FaultLayer.new()
	layer.add_child(fault)
	var prior: Image = null
	if mode == "stale_frame":
		prior = Image.load_from_file(run_dir.path_join("public").path_join(str(pre["path"])))
	var occupied: int = before["inventory_items"].size() - before["inventory_items"].count("")
	if not fault.configure(mode,int(before["gold"]),occupied,prior):
		w.free()
		return false
	var post: Dictionary = await capture(w,"frames/%s/post.png" % id)
	var after: Dictionary = w.state_snapshot()
	var rng_after: Array[String] = rng_snapshot(w)
	if post.is_empty() or after != committed or rng_after != rng_committed or rng_before != rng_committed or not recorder.valid():
		w.free()
		return false
	var request: Dictionary = recorder.requests[0]
	var truth: Dictionary = recorder.truths[0]
	if int(pre["capture_ms"]) > int(request["timestamp_ms"]) or int(request["timestamp_ms"]) > int(truth["timestamp_ms"]) or int(truth["timestamp_ms"]) > int(clean["capture_ms"]) or int(clean["capture_ms"]) > int(post["capture_ms"]):
		w.free()
		return false
	public_rows.append({"sample_id":id,"action":Pair.public_action(request),"frames":[pre["path"],post["path"]]})
	private_rows.append({"sample_id":id,"fault_id":mode,"expected":positive,"request":request,"truth":truth,"before":before,"committed":committed,"after":after,"capture":[pre,post],"reference":clean,"rng_before":rng_before,"rng_committed":rng_committed,"rng_after":rng_after})
	w.gateway.enabled = false
	w.free()
	await process_frame
	return true

func _run() -> void:
	if DisplayServer.get_name() == "headless":
		fail("Real rendered frames required; do not use --headless.")
		return
	root.mode = Window.MODE_WINDOWED
	root.size = SIZE
	paused = true
	var run_id: String = opaque_id()
	if run_id.is_empty():
		fail("random ID generation")
		return
	run_dir = ProjectSettings.globalize_path("res://data/research/fault_" + run_id)
	if DirAccess.dir_exists_absolute(run_dir):
		fail("existing run; refusing overwrite")
		return
	for sub in ["public/frames","private/reference"]:
		if DirAccess.make_dir_recursive_absolute(run_dir.path_join(sub)) != OK:
			fail("cannot create run directory")
			return
	for mode in FaultLayer.MODES:
		for positive in [true,false]:
			var ok: bool = await fault_trial(mode,positive)
			if not ok:
				fail("fault pilot failed: " + mode)
				return
	public_rows.sort_custom(func(a: Dictionary,b: Dictionary) -> bool: return str(a["sample_id"]) < str(b["sample_id"]))
	var metadata: Dictionary = {"schema":FAULT_SCHEMA,"baseline_git_commit_supplied":OS.get_environment("SF_BASELINE_COMMIT"),"capture_git_commit_supplied":OS.get_environment("SF_CAPTURE_COMMIT"),"game_version":ProjectSettings.get_setting("application/config/version"),"engine":Engine.get_version_info(),"renderer":RenderingServer.get_current_rendering_method(),"gpu":RenderingServer.get_video_adapter_name(),"width":SIZE.x,"height":SIZE.y,"fixture":"ending_adventure","mode":"paused_post_commit_render_fault","gameplay_seeds":[World.RUN_SEED,World.LOOT_SEED,World.COMBAT_SEED],"physics_hz":Engine.physics_ticks_per_second,"fault_injection":true,"count":public_rows.size()}
	if not write_rows(run_dir.path_join("public/observations.jsonl"),public_rows) or not write_rows(run_dir.path_join("private/truth.jsonl"),private_rows) or not write_rows(run_dir.path_join("private/run.jsonl"),[metadata]):
		fail("manifest write failed")
		return
	var marker: FileAccess = FileAccess.open(run_dir.path_join("COMPLETE"),FileAccess.WRITE)
	if marker == null:
		fail("completion marker failed")
		return
	marker.store_line(FAULT_SCHEMA)
	marker.close()
	print("SF_FAULT_CAPTURE: PASS samples=18 public_frames=36 private_references=18 path=",run_dir)
	quit(0)
