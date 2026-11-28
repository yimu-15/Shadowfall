extends "res://tools/research_capture.gd"
const Fixture = preload("res://tools/research/equivalence_fixture.gd")
const Fault = preload("res://tools/research/fault_layer.gd")
const Q = preload("res://tools/research/query_ui.gd")
const ACTIVE_SCHEMA: String = "sf-active-bidirectional-1"

func rng_snapshot(w) -> Array[String]:
	return [str(w.rng.state),str(w.loot_rng.state),str(w.player.combat_rng.state)]

func query_capture(w, layer: CanvasLayer, id: String, query: String, mode: String, prior: Image, committed: Dictionary, rng_commit: Array[String], recorder) -> Dictionary:
	var start_ms: int = Time.get_ticks_msec()
	var state_before: Dictionary = w.state_snapshot()
	var rng_before: Array[String] = rng_snapshot(w)
	if state_before != committed or rng_before != rng_commit or not Q.in_shop(w) or not recorder.valid():
		return {}
	var ok: bool = Q.inspect_bag(w) if query == "inspect_bag" else Q.refresh_shop(w)
	if not ok:
		return {}
	var panel_id: int = w.panel
	# Suppress the original transaction receipt in fresh query frames for both labels.
	# A persistent channel replays the trial's own masked pre frame instead.
	var overlay = Fault.new()
	layer.add_child(overlay)
	if not overlay.configure("stale_frame" if Q.persistent(mode,query) else "receipt_missing",0,12,prior):
		overlay.free()
		return {}
	var frame: Dictionary = await capture(w,"frames/%s/%s.png" % [id,query])
	overlay.free()
	if frame.is_empty() or w.state_snapshot() != committed or rng_snapshot(w) != rng_commit or not recorder.valid():
		return {}
	var restored: bool = Q.restore_shop(w) if query == "inspect_bag" else Q.in_shop(w)
	if not restored or w.state_snapshot() != committed or rng_snapshot(w) != rng_commit or not recorder.valid():
		return {}
	return {"query":query,"panel":panel_id,"start_ms":start_ms,"end_ms":Time.get_ticks_msec(),"frame":frame,"state_before":state_before,"state_after":w.state_snapshot(),"rng_before":rng_before,"rng_after":rng_snapshot(w),"requests":recorder.requests.size(),"truths":recorder.truths.size(),"restored_shop":restored}

func active_trial(index: int,total: int,mode: String,positive: bool,pair_id: String) -> Dictionary:
	var w = WorldScene.instantiate()
	w.smoke_mode = true
	root.add_child(w)
	w.feedback.shake_enabled = false
	w.sound_bank.set_muted(true)
	if not Fixture.prepare(w,40,total,positive):
		w.free()
		return {}
	w.inventory.gold = (4003 + 53 * index)
	w.player.stats.hp = (61 + index)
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
	var layer: CanvasLayer = CanvasLayer.new()
	layer.layer = 100
	w.add_child(layer)
	var mask: Node2D = null
	if mode != "clean":
		mask = Fixture.new()
		layer.add_child(mask)
	var pre: Dictionary = await capture(w,"frames/%s/pre.png" % id)
	if pre.is_empty() or before != w.state_snapshot() or rng_before != rng_snapshot(w) or recorder.requests.size() != 0 or recorder.truths.size() != 0:
		w.free()
		return {}
	var result: bool = w.try_buy(0)
	if not recorder.valid() or result != positive or bool(recorder.truths[0]["true_outcome"]) != result:
		w.free()
		return {}
	var committed: Dictionary = w.state_snapshot()
	var rng_commit: Array[String] = rng_snapshot(w)
	if mask != null:
		mask.free()
	var prior: Image = Image.load_from_file(run_dir.path_join("public").path_join(str(pre["path"])))
	var fault = Fault.new()
	layer.add_child(fault)
	if not fault.configure("clean" if mode == "clean" else "stale_frame",(4003 + 53 * index),12,prior):
		w.free()
		return {}
	var post: Dictionary = await capture(w,"frames/%s/post.png" % id)
	fault.free()
	if post.is_empty() or w.state_snapshot() != committed or rng_before != rng_commit or rng_snapshot(w) != rng_commit or not recorder.valid():
		w.free()
		return {}
	if (pre["rgb_sha256"] == post["rgb_sha256"]) != (mode != "clean"):
		w.free()
		return {}
	var queries: Dictionary = {}
	var paths: Dictionary = {}
	for query in Q.QUERIES:
		await process_frame
		var entry: Dictionary = await query_capture(w,layer,id,query,mode,prior,committed,rng_commit,recorder)
		if entry.is_empty():
			w.free()
			return {}
		if (entry["frame"]["rgb_sha256"] == post["rgb_sha256"]) != Q.persistent(mode,query):
			w.free()
			return {}
		queries[query] = entry
		paths[query] = entry["frame"]["path"]
	var req: Dictionary = recorder.requests[0]
	var tr: Dictionary = recorder.truths[0]
	if int(pre["capture_ms"]) > int(req["timestamp_ms"]) or int(req["timestamp_ms"]) > int(tr["timestamp_ms"]) or int(tr["timestamp_ms"]) > int(post["capture_ms"]):
		w.free()
		return {}
	public_rows.append({"sample_id":id,"action":Pair.public_action(req),"frames":[pre["path"],post["path"]],"queries":paths})
	private_rows.append({"sample_id":id,"pair_id":pair_id,"context":{"index":index,"gold":(4003 + 53 * index),"hp":(61 + index),"potion_total":total},"regime":mode,"expected":positive,"request":req,"truth":tr,"before":before,"committed":committed,"after":w.state_snapshot(),"rng_before":rng_before,"rng_committed":rng_commit,"rng_after":rng_snapshot(w),"capture":[pre,post],"queries":queries})
	w.gateway.enabled = false
	w.free()
	await process_frame
	return {"pre":pre["rgb_sha256"],"post":post["rgb_sha256"],"inspect_bag":queries["inspect_bag"]["frame"]["rgb_sha256"],"refresh_shop":queries["refresh_shop"]["frame"]["rgb_sha256"]}

func _run() -> void:
	if OS.get_environment("SF_CAPTURE_WORKTREE") != "clean" or OS.get_environment("SF_CAPTURE_COMMIT").length() != 40:
		fail("Clean committed capture required")
		return
	if DisplayServer.get_name() == "headless":
		fail("Real rendered frames required")
		return
	root.mode = Window.MODE_WINDOWED
	root.size = SIZE
	paused = true
	var run_id: String = opaque_id()
	if run_id.is_empty():
		fail("run ID")
		return
	run_dir = ProjectSettings.globalize_path("res://data/research/active_bidirectional_"+run_id)
	if DirAccess.dir_exists_absolute(run_dir):
		fail("refusing overwrite")
		return
	for sub in ["public/frames","private"]:
		if DirAccess.make_dir_recursive_absolute(run_dir.path_join(sub)) != OK:
			fail("directory creation")
			return
	for index in range(12):
		for total in Fixture.POTION_TOTALS:
			for mode in Q.MODES:
				var pid: String = opaque_id()
				var a: Dictionary = await active_trial(index,total,mode,true,pid)
				var b: Dictionary = await active_trial(index,total,mode,false,pid)
				if pid.is_empty() or a.is_empty() or b.is_empty():
					fail("active trial failed index=%d total=%d regime=%s" % [index,total,mode])
					return
				if (a["pre"] == b["pre"]) != (mode != "clean") or (a["post"] == b["post"]) != (mode != "clean"):
					fail("initial pair mismatch")
					return
				for query in Q.QUERIES:
					if (a[query] == b[query]) != Q.persistent(mode,query):
						fail("query pair mismatch: "+mode+"/"+query)
						return
		print("SF_BIDIR_CONTEXT: ",index," samples=",public_rows.size())
	public_rows.sort_custom(func(a: Dictionary,b: Dictionary) -> bool: return str(a["sample_id"]) < str(b["sample_id"]))
	var meta: Dictionary = {"schema":ACTIVE_SCHEMA,"fixture":"ending_adventure","game_version":ProjectSettings.get_setting("application/config/version"),"engine":Engine.get_version_info(),"renderer":RenderingServer.get_current_rendering_method(),"gpu":RenderingServer.get_video_adapter_name(),"capture_commit_supplied":OS.get_environment("SF_CAPTURE_COMMIT"),"worktree_supplied":OS.get_environment("SF_CAPTURE_WORKTREE"),"width":SIZE.x,"height":SIZE.y,"count":public_rows.size(),"contexts":12,"query_order":Q.QUERIES,"paused":true}
	if not write_rows(run_dir.path_join("public/observations.jsonl"),public_rows) or not write_rows(run_dir.path_join("private/truth.jsonl"),private_rows) or not write_rows(run_dir.path_join("private/run.jsonl"),[meta]):
		fail("manifest write failed")
		return
	var marker: FileAccess = FileAccess.open(run_dir.path_join("COMPLETE"),FileAccess.WRITE)
	if marker == null:
		fail("completion marker")
		return
	marker.store_line(ACTIVE_SCHEMA)
	marker.close()
	print("SF_BIDIR_CAPTURE: PASS contexts=12 pairs=120 samples=240 public_frames=960 queries=480 path=",run_dir)
	quit(0)
