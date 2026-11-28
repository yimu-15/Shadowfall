extends "res://tools/research_capture.gd"
const Fault = preload("res://tools/research/fault_layer.gd")
const Q = preload("res://tools/research/query_ui.gd")
const CF_SCHEMA: String = "sf-counterfactual-holdout-1"

# Harness only: identical feasible inventory on both branches.
func prepare_layout(w, index: int, layout: int) -> bool:
	var bag = w.inventory
	if not bag.expanded or bag.slots.size() != 12 or bag.slots.count("") != 12:
		return false
	for i in range(12):
		bag.slots[i] = "rusted_blade" if (layout != 2 and layout != 5) or i % 2 == 1 else ""
	bag.potion_extra.clear()
	var slots: Array[int] = []
	var amounts: Array[int] = []
	match layout:
		0:
			slots.assign([0,4])
			amounts.assign([1 + index % 3,5])
		1:
			slots.assign([6,9])
			amounts.assign([2 + index % 2,5])
		2:
			slots.assign([2,7])
			amounts.assign([5,5 if index % 2 == 0 else 1 + index % 4])
		3:
			slots.assign([1,5])
			amounts.assign([3,5])
		4:
			slots.assign([3,7])
			amounts.assign([5,1+index%3])
		5:
			slots.assign([4,6])
			amounts.assign([5,5])
		_:
			return false
	for j in range(2):
		bag.slots[slots[j]] = "health_potion"
		bag.potion_extra[slots[j]] = amounts[j]-1
	bag.gold = 5003 + 67 * index
	w.player.stats.hp = 71 + index
	return bag.can_accept("health_potion") and bag.gold >= 10 and w.player.stats.hp <= w.player.stats.max_hp

func rng_snapshot(w) -> Array[String]:
	return [str(w.rng.state),str(w.loot_rng.state),str(w.player.combat_rng.state)]

func query_capture(w, layer: CanvasLayer, id: String, query: String, mode: String, prior: Image, committed: Dictionary, rng_commit: Array[String], recorder) -> Dictionary:
	var start_ms: int = Time.get_ticks_msec()
	var state_before: Dictionary = w.state_snapshot()
	var rng_before: Array[String] = rng_snapshot(w)
	if state_before != committed or rng_before != rng_commit or not Q.in_shop(w) or not recorder.valid():
		printerr("SF_CF_STAGE_FAIL Q01 query=",query," state_ok=",state_before == committed," rng_ok=",rng_before == rng_commit," in_shop=",Q.in_shop(w)," recorder_ok=",recorder.valid())
		return {}
	var ok: bool = Q.inspect_bag(w) if query == "inspect_bag" else Q.refresh_shop(w)
	if not ok:
		printerr("SF_CF_STAGE_FAIL Q02 query=",query," panel=",w.panel," inventory_open=",w.player.inventory_open)
		return {}
	var panel_id: int = w.panel
	# Suppress the original transaction receipt in fresh query frames for both labels.
	# A persistent channel replays the trial's own same-panel pre frame instead.
	var overlay = Fault.new()
	layer.add_child(overlay)
	if not overlay.configure("stale_frame" if Q.persistent(mode,query) else "receipt_missing",0,12,prior):
		printerr("SF_CF_STAGE_FAIL Q03 query=",query," mode=",mode)
		overlay.free()
		return {}
	var frame: Dictionary = await capture(w,"frames/%s/%s.png" % [id,query])
	overlay.free()
	if frame.is_empty() or w.state_snapshot() != committed or rng_snapshot(w) != rng_commit or not recorder.valid():
		printerr("SF_CF_STAGE_FAIL Q04 query=",query," frame_empty=",frame.is_empty()," state_ok=",w.state_snapshot() == committed," rng_ok=",rng_snapshot(w) == rng_commit," recorder_ok=",recorder.valid())
		return {}
	var restored: bool = Q.restore_shop(w) if query == "inspect_bag" else Q.in_shop(w)
	if not restored or w.state_snapshot() != committed or rng_snapshot(w) != rng_commit or not recorder.valid():
		printerr("SF_CF_STAGE_FAIL Q05 query=",query," restored=",restored," panel=",w.panel," state_ok=",w.state_snapshot() == committed," rng_ok=",rng_snapshot(w) == rng_commit," recorder_ok=",recorder.valid())
		return {}
	return {"query":query,"panel":panel_id,"start_ms":start_ms,"end_ms":Time.get_ticks_msec(),"frame":frame,"state_before":state_before,"state_after":w.state_snapshot(),"rng_before":rng_before,"rng_after":rng_snapshot(w),"requests":recorder.requests.size(),"truths":recorder.truths.size(),"restored_shop":restored}

func cf_trial(index: int, layout: int, mode: String, execute: bool, pair_id: String) -> Dictionary:
	var w = WorldScene.instantiate()
	w.smoke_mode = true
	root.add_child(w)
	w.feedback.shake_enabled = false
	w.sound_bank.set_muted(true)
	if not prepare_layout(w,index,layout):
		printerr("SF_CF_STAGE_FAIL T01 layout=",layout," expanded=",w.inventory.expanded," slots=",w.inventory.slots," gold=",w.inventory.gold," hp=",w.player.stats.hp," max_hp=",w.player.stats.max_hp," can_accept=",w.inventory.can_accept("health_potion"))
		w.free()
		return {}
	w.player.global_position = World.MERCHANT
	if not w.try_interact():
		printerr("SF_CF_STAGE_FAIL T02 merchant=",w.merchant_available()," ready=",w._ready_for_item()," open=",w.player.inventory_open," in_town=",w.in_town)
		w.free()
		return {}
	w.update_exploration_camera()
	var camera: Camera2D = w.get_node("WorldCamera")
	camera.make_current()
	camera.force_update_scroll()
	var id: String = opaque_id()
	if id.is_empty() or DirAccess.make_dir_recursive_absolute(run_dir.path_join("public/frames").path_join(id)) != OK:
		printerr("SF_CF_STAGE_FAIL T03 sample directory")
		w.free()
		return {}
	var recorder = Pair.new()
	w.gateway.observation_event.connect(recorder.on_request)
	w.gateway.truth_record.connect(recorder.on_truth)
	w.gateway.enabled = true
	var before: Dictionary = w.state_snapshot()
	var rng_before: Array[String] = rng_snapshot(w)
	# Uniform footer suppression in both pre views and both query channels.
	# A stale query therefore has no artificial mask-presence indicator.
	var layer: CanvasLayer = CanvasLayer.new()
	layer.layer = 100
	w.add_child(layer)
	var pre_mask = Fault.new()
	layer.add_child(pre_mask)
	if not pre_mask.configure("receipt_missing",0,0):
		printerr("SF_CF_STAGE_FAIL T04 pre mask")
		w.free()
		return {}
	# Capture real pre-bag through normal UI before the requested action.
	# First input follows a process frame, just like the post-action query path.
	await process_frame
	if not Q.inspect_bag(w):
		printerr("SF_CF_STAGE_FAIL T05 pre_bag switch panel=",w.panel," open=",w.player.inventory_open," shop_pressed=",Input.is_action_pressed(&"shop"))
		w.free()
		return {}
	var pre_bag: Dictionary = await capture(w,"frames/%s/pre_bag.png" % id)
	await process_frame
	if pre_bag.is_empty() or not Q.restore_shop(w):
		printerr("SF_CF_STAGE_FAIL T06 pre_bag_empty=",pre_bag.is_empty()," panel=",w.panel," open=",w.player.inventory_open)
		w.free()
		return {}
	var pre: Dictionary = await capture(w,"frames/%s/pre.png" % id)
	if pre.is_empty() or before != w.state_snapshot() or rng_before != rng_snapshot(w) or recorder.requests.size() != 0 or recorder.truths.size() != 0 or not Q.in_shop(w) or not w.inventory.can_accept("health_potion") or not w._ready_for_item() or not w.merchant_available():
		printerr("SF_CF_STAGE_FAIL T07 pre_empty=",pre.is_empty()," state_ok=",before == w.state_snapshot()," rng_ok=",rng_before == rng_snapshot(w)," requests=",recorder.requests.size()," truths=",recorder.truths.size()," in_shop=",Q.in_shop(w)," feasible=",w.inventory.can_accept("health_potion")," ready=",w._ready_for_item()," merchant=",w.merchant_available())
		if before != w.state_snapshot():
			printerr("SF_CF_STATE_DIFF before=",JSON.stringify(before)," after=",JSON.stringify(w.state_snapshot()))
		w.free()
		return {}
	pre_mask.free()
	var result: bool = false
	if execute:
		result = w.try_buy(0)
	else:
		# A research-only dropped dispatch. Record the same request; never call Shop.buy.
		# No forged mutation, no change to normal production logic.
		var action_id: int = w.gateway.begin_action("buy",{"shop_row":0})
		w.hud.message("交易请求未执行")
		w._trade_truth(action_id,false,"health_potion",w.inventory.gold)
	if not recorder.valid() or result != execute or bool(recorder.truths[0]["true_outcome"]) != result:
		printerr("SF_CF_STAGE_FAIL T08 execute=",execute," result=",result," requests=",recorder.requests.size()," truths=",recorder.truths.size()," valid=",recorder.valid()," notice=",w.hud.notice)
		w.free()
		return {}
	var committed: Dictionary = w.state_snapshot()
	var rng_commit: Array[String] = rng_snapshot(w)
	var prior: Image = Image.load_from_file(run_dir.path_join("public").path_join(str(pre["path"])))
	var prior_bag: Image = Image.load_from_file(run_dir.path_join("public").path_join(str(pre_bag["path"])))
	var fault = Fault.new()
	layer.add_child(fault)
	if not fault.configure("clean" if mode == "clean" else "stale_frame",0,0,prior):
		printerr("SF_CF_STAGE_FAIL T09 mode=",mode," prior_null=",prior == null)
		w.free()
		return {}
	var post: Dictionary = await capture(w,"frames/%s/post.png" % id)
	fault.free()
	if post.is_empty() or w.state_snapshot() != committed or rng_before != rng_commit or rng_snapshot(w) != rng_commit or not recorder.valid():
		printerr("SF_CF_STAGE_FAIL T10 post_empty=",post.is_empty()," state_ok=",w.state_snapshot() == committed," rng_action_ok=",rng_before == rng_commit," rng_render_ok=",rng_snapshot(w) == rng_commit," recorder_ok=",recorder.valid())
		w.free()
		return {}
	if mode != "clean" and pre["rgb_sha256"] != post["rgb_sha256"]:
		printerr("SF_CF_STAGE_FAIL T11 replay mismatch mode=",mode)
		w.free()
		return {}
	var queries: Dictionary = {}
	var paths: Dictionary = {}
	for query in Q.QUERIES:
		await process_frame
		var entry: Dictionary = await query_capture(w,layer,id,query,mode,prior_bag if query == "inspect_bag" else prior,committed,rng_commit,recorder)
		if entry.is_empty():
			printerr("SF_CF_STAGE_FAIL T12 query=",query)
			w.free()
			return {}
		queries[query] = entry
		paths[query] = entry["frame"]["path"]
	var req: Dictionary = recorder.requests[0]
	var tr: Dictionary = recorder.truths[0]
	if int(pre_bag["capture_ms"]) > int(pre["capture_ms"]) or int(pre["capture_ms"]) > int(req["timestamp_ms"]) or int(req["timestamp_ms"]) > int(tr["timestamp_ms"]) or int(tr["timestamp_ms"]) > int(post["capture_ms"]):
		printerr("SF_CF_STAGE_FAIL T13 chronology")
		w.free()
		return {}
	public_rows.append({"sample_id":id,"action":Pair.public_action(req),"frames":[pre["path"],post["path"]],"pre_bag":pre_bag["path"],"queries":paths})
	private_rows.append({"sample_id":id,"pair_id":pair_id,"context":{"index":index,"layout":layout},"regime":mode,"dispatch":"executed" if execute else "dropped","expected":execute,"request":req,"truth":tr,"before":before,"committed":committed,"after":w.state_snapshot(),"rng_before":rng_before,"rng_committed":rng_commit,"rng_after":rng_snapshot(w),"capture":[pre,post],"pre_bag":pre_bag,"queries":queries})
	w.gateway.enabled = false
	w.free()
	await process_frame
	return {"pre":pre["rgb_sha256"],"pre_bag":pre_bag["rgb_sha256"],"post":post["rgb_sha256"],"inspect_bag":queries["inspect_bag"]["frame"]["rgb_sha256"],"refresh_shop":queries["refresh_shop"]["frame"]["rgb_sha256"],"before":before,"rng":rng_before}

func _run() -> void:
	if OS.get_environment("SF_CAPTURE_WORKTREE") != "clean" or OS.get_environment("SF_CAPTURE_COMMIT").length() != 40:
		fail("Clean committed capture required")
		return
	if DisplayServer.get_name() == "headless":
		fail("Real rendered frames required")
		return
	if OS.get_environment("SF_FREEZE_SHA").length() != 64:
		fail("Frozen bundle required")
		return
	var split: String = OS.get_environment("SF_CF_SPLIT")
	if split != "holdout_smoke" and split != "holdout":
		fail("Set SF_CF_SPLIT to holdout_smoke or holdout")
		return
	root.mode = Window.MODE_WINDOWED
	root.size = SIZE
	paused = true
	var run_id: String = opaque_id()
	if run_id.is_empty():
		fail("run ID")
		return
	run_dir = ProjectSettings.globalize_path("res://data/research/counterfactual_"+split+"_"+run_id)
	if DirAccess.dir_exists_absolute(run_dir):
		fail("refusing overwrite")
		return
	for sub in ["public/frames","private"]:
		if DirAccess.make_dir_recursive_absolute(run_dir.path_join(sub)) != OK:
			fail("directory creation")
			return
	var indices: Array[int] = []
	if split == "holdout_smoke":
		indices.assign([18])
	else:
		indices.assign(range(6,18))
	for index in indices:
		for layout in range(6):
			for mode in Q.MODES:
				var pid: String = opaque_id()
				var first: bool = (index + layout + Q.MODES.find(mode)) % 2 == 0
				if pid.is_empty():
					fail("pair ID generation")
					return
				var a: Dictionary = await cf_trial(index,layout,mode,first,pid)
				if a.is_empty():
					fail("trial failed index=%d layout=%d regime=%s execute=%s branch=A" % [index,layout,mode,str(first)])
					return
				var b: Dictionary = await cf_trial(index,layout,mode,not first,pid)
				if b.is_empty():
					fail("trial failed index=%d layout=%d regime=%s execute=%s branch=B" % [index,layout,mode,str(not first)])
					return
				if a["before"] != b["before"] or a["rng"] != b["rng"] or a["pre"] != b["pre"] or a["pre_bag"] != b["pre_bag"]:
					fail("counterfactual initial mismatch")
					return
				if (a["post"] == b["post"]) != (mode != "clean"):
					fail("initial contrast mismatch")
					return
				for query in Q.QUERIES:
					if (a[query] == b[query]) != Q.persistent(mode,query):
						fail("query contrast mismatch: "+mode+"/"+query)
						return
		print("SF_CF_CONTEXT: ",index," samples=",public_rows.size())
	public_rows.sort_custom(func(a: Dictionary,b: Dictionary) -> bool: return str(a["sample_id"]) < str(b["sample_id"]))
	var meta: Dictionary = {"schema":CF_SCHEMA,"split":split,"fixture":"ending_adventure","game_version":ProjectSettings.get_setting("application/config/version"),"engine":Engine.get_version_info(),"renderer":RenderingServer.get_current_rendering_method(),"gpu":RenderingServer.get_video_adapter_name(),"capture_commit_supplied":OS.get_environment("SF_CAPTURE_COMMIT"),"worktree_supplied":OS.get_environment("SF_CAPTURE_WORKTREE"),"width":SIZE.x,"height":SIZE.y,"count":public_rows.size(),"contexts":indices.size(),"query_order":Q.QUERIES,"paused":true,"failure_mechanism":"research_dispatch_drop","freeze_sha256":OS.get_environment("SF_FREEZE_SHA")}
	if not write_rows(run_dir.path_join("public/observations.jsonl"),public_rows) or not write_rows(run_dir.path_join("private/truth.jsonl"),private_rows) or not write_rows(run_dir.path_join("private/run.jsonl"),[meta]):
		fail("manifest write failed")
		return
	var marker: FileAccess = FileAccess.open(run_dir.path_join("COMPLETE"),FileAccess.WRITE)
	if marker == null:
		fail("completion marker")
		return
	marker.store_line(CF_SCHEMA)
	marker.close()
	print("SF_CF_CAPTURE: PASS split=",split," contexts=",indices.size()," pairs=",(public_rows.size() >> 1)," samples=",public_rows.size()," frames=",public_rows.size()*5," path=",run_dir)
	quit(0)
