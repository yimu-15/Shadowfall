extends "res://tools/research_capture.gd"
const Fixture = preload("res://tools/research/equivalence_fixture.gd")
const Fault = preload("res://tools/research/fault_layer.gd")
const DS = preload("res://tools/research/dataset_fixture.gd")
const DS_SCHEMA: String = "sf-dataset-1"

func rng_snapshot(w) -> Array[String]:
	return [str(w.rng.state),str(w.loot_rng.state),str(w.player.combat_rng.state)]

func reference(w: Node, rel: String) -> Dictionary:
	redraw_tree(w)
	await process_frame
	await RenderingServer.frame_post_draw
	var img: Image = root.get_texture().get_image()
	if img == null or img.is_empty() or img.get_size() != SIZE:
		return {}
	img.convert(Image.FORMAT_RGB8)
	var path: String = run_dir.path_join("private").path_join(rel)
	if img.save_png(path) != OK:
		return {}
	return {"path":rel,"width":SIZE.x,"height":SIZE.y,"rgb_sha256":Pair.rgb_hash(img),"png_sha256":FileAccess.get_sha256(path),"observed_tick":Engine.get_physics_frames(),"capture_ms":Time.get_ticks_msec()}

func dataset_trial(index: int,total: int,mode: String,positive: bool,pair_id: String) -> Dictionary:
	var gold: int = DS.gold(index)
	var composite: bool = mode == DS.COMPOSITE
	var w = WorldScene.instantiate()
	w.smoke_mode = true
	root.add_child(w)
	w.feedback.shake_enabled = false
	w.sound_bank.set_muted(true)
	if not DS.setup(w,index,total,positive):
		w.free()
		return {}
	w.player.global_position = World.MERCHANT
	if not w.try_interact():
		w.free()
		return {}
	w.update_exploration_camera()
	var camera: Camera2D = w.get_node("WorldCamera")
	camera.make_current()
	camera.force_update_scroll()
	var id: String = opaque_id()
	if id.is_empty() or DirAccess.make_dir_recursive_absolute(run_dir.path_join("public/frames").path_join(id)) != OK:
		w.free()
		return {}
	var recorder = Pair.new()
	w.gateway.observation_event.connect(recorder.on_request)
	w.gateway.truth_record.connect(recorder.on_truth)
	w.gateway.enabled = true
	var before: Dictionary = w.state_snapshot()
	var rng_before: Array[String] = rng_snapshot(w)
	var clean_pre: Dictionary = await reference(w,"reference/%s_pre.png" % id)
	var layer: CanvasLayer = CanvasLayer.new()
	layer.layer = 100
	w.add_child(layer)
	var mask: Node2D = null
	if composite:
		mask = Fixture.new()
		layer.add_child(mask)
	var pre: Dictionary = await capture(w,"frames/%s/pre.png" % id)
	if clean_pre.is_empty() or pre.is_empty() or before != w.state_snapshot() or rng_before != rng_snapshot(w) or recorder.requests.size() != 0 or recorder.truths.size() != 0:
		w.free()
		return {}
	var result: bool = w.try_buy(0)
	if not recorder.valid() or result != positive or bool(recorder.truths[0]["true_outcome"]) != result:
		w.free()
		return {}
	var committed: Dictionary = w.state_snapshot()
	var rng_committed: Array[String] = rng_snapshot(w)
	if mask != null:
		mask.free()
	var clean_post: Dictionary = await reference(w,"reference/%s_post.png" % id)
	var prior: Image = Image.load_from_file(run_dir.path_join("public").path_join(str(pre["path"])))
	var fault = Fault.new()
	layer.add_child(fault)
	if clean_post.is_empty() or not fault.configure("stale_frame" if composite else mode,gold,12,prior):
		w.free()
		return {}
	var post: Dictionary = await capture(w,"frames/%s/post.png" % id)
	var after: Dictionary = w.state_snapshot()
	var rng_after: Array[String] = rng_snapshot(w)
	var req: Dictionary = recorder.requests[0]
	var tr: Dictionary = recorder.truths[0]
	if post.is_empty() or after != committed or rng_before != rng_committed or rng_after != rng_committed or not recorder.valid():
		w.free()
		return {}
	if int(clean_pre["capture_ms"]) > int(pre["capture_ms"]) or int(pre["capture_ms"]) > int(req["timestamp_ms"]) or int(req["timestamp_ms"]) > int(tr["timestamp_ms"]) or int(tr["timestamp_ms"]) > int(clean_post["capture_ms"]) or int(clean_post["capture_ms"]) > int(post["capture_ms"]):
		w.free()
		return {}
	if (pre["rgb_sha256"] != clean_pre["rgb_sha256"]) != composite or (post["rgb_sha256"] == clean_post["rgb_sha256"]) != (mode == "clean"):
		w.free()
		return {}
	if (composite or mode == "stale_frame") and pre["rgb_sha256"] != post["rgb_sha256"]:
		w.free()
		return {}
	var public_action: Dictionary = Pair.public_action(req)
	public_rows.append({"sample_id":id,"action":public_action,"frames":[pre["path"],post["path"]]})
	private_rows.append({"sample_id":id,"pair_id":pair_id,"fault_id":mode,"context":{"index":index,"gold":gold,"hp":DS.hp(index),"potion_total":total},"expected":positive,"request":req,"truth":tr,"before":before,"committed":committed,"after":after,"capture":[pre,post],"references":[clean_pre,clean_post],"rng_before":rng_before,"rng_committed":rng_committed,"rng_after":rng_after})
	w.gateway.enabled = false
	w.free()
	await process_frame
	return {"action":public_action,"pre":pre["rgb_sha256"],"post":post["rgb_sha256"],"clean_pre":clean_pre["rgb_sha256"],"clean_post":clean_post["rgb_sha256"]}

func _run() -> void:
	if DisplayServer.get_name() == "headless":
		fail("Real rendered frames required; do not use --headless.")
		return
	var profile: String = OS.get_environment("SF_DATASET_PROFILE")
	var indices: Array[int] = DS.indices(profile)
	if indices.is_empty() or OS.get_environment("SF_CAPTURE_WORKTREE") != "clean" or OS.get_environment("SF_CAPTURE_COMMIT").length() != 40:
		fail("Use clean-worktree capture wrapper with explicit profile")
		return
	root.mode = Window.MODE_WINDOWED
	root.size = SIZE
	paused = true
	var run_id: String = opaque_id()
	if run_id.is_empty():
		fail("random ID generation")
		return
	run_dir = ProjectSettings.globalize_path("res://data/research/dataset_"+profile+"_"+run_id)
	if DirAccess.dir_exists_absolute(run_dir):
		fail("existing run; refusing overwrite")
		return
	for sub in ["public/frames","private/reference"]:
		if DirAccess.make_dir_recursive_absolute(run_dir.path_join(sub)) != OK:
			fail("cannot create run directory")
			return
	var modes: Array[String] = Fault.MODES.duplicate()
	modes.append(DS.COMPOSITE)
	var pairs: int = 0
	for index in indices:
		for total in Fixture.POTION_TOTALS:
			for mode in modes:
				var pair_id: String = opaque_id()
				if pair_id.is_empty():
					fail("pair ID generation")
					return
				var a: Dictionary = await dataset_trial(index,total,mode,true,pair_id)
				var b: Dictionary = await dataset_trial(index,total,mode,false,pair_id)
				if a.is_empty() or b.is_empty():
					fail("trial failed context=%d total=%d mode=%s" % [index,total,mode])
					return
				if a["action"] != b["action"] or a["clean_pre"] == b["clean_pre"] or a["clean_post"] == b["clean_post"]:
					fail("paired clean contrast/action mismatch")
					return
				if mode == DS.COMPOSITE and (a["pre"] != b["pre"] or a["post"] != b["post"]):
					fail("cross-label RGB mismatch context=%d total=%d" % [index,total])
					return
				pairs += 1
		print("SF_DATASET_CONTEXT: ",index," samples=",public_rows.size())
	public_rows.sort_custom(func(a: Dictionary,b: Dictionary) -> bool: return str(a["sample_id"]) < str(b["sample_id"]))
	var meta: Dictionary = {"schema":DS_SCHEMA,"profile":profile,"baseline_git_commit_supplied":OS.get_environment("SF_BASELINE_COMMIT"),"capture_git_commit_supplied":OS.get_environment("SF_CAPTURE_COMMIT"),"capture_worktree_supplied":OS.get_environment("SF_CAPTURE_WORKTREE"),"game_version":ProjectSettings.get_setting("application/config/version"),"engine":Engine.get_version_info(),"renderer":RenderingServer.get_current_rendering_method(),"gpu":RenderingServer.get_video_adapter_name(),"width":SIZE.x,"height":SIZE.y,"fixture":"ending_adventure","mode":"paused_controlled_buy_dataset","gameplay_seeds":[World.RUN_SEED,World.LOOT_SEED,World.COMBAT_SEED],"physics_hz":Engine.physics_ticks_per_second,"fault_injection":true,"count":public_rows.size(),"pairs":pairs}
	if not write_rows(run_dir.path_join("public/observations.jsonl"),public_rows) or not write_rows(run_dir.path_join("private/truth.jsonl"),private_rows) or not write_rows(run_dir.path_join("private/run.jsonl"),[meta]):
		fail("manifest write failed")
		return
	var marker: FileAccess = FileAccess.open(run_dir.path_join("COMPLETE"),FileAccess.WRITE)
	if marker == null:
		fail("completion marker failed")
		return
	marker.store_line(DS_SCHEMA)
	marker.close()
	print("SF_DATASET_CAPTURE: PASS profile=",profile," contexts=",indices.size()," pairs=",pairs," samples=",public_rows.size()," public_frames=",2*public_rows.size()," private_references=",2*public_rows.size()," path=",run_dir)
	quit(0)
