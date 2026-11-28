extends "res://tools/research_counterfactual_holdout.gd"
# Additive research harness; original frozen files are not modified.
const MULTI_SCHEMA: String = "sf-multi-action-1"
const ACTIONS: Array[String] = ["buy","sell","equip","use_potion"]

class MultiRecorder extends RefCounted:
	var requests: Array[Dictionary] = []
	var truths: Array[Dictionary] = []
	func on_request(r: Dictionary) -> void:
		requests.append(r.duplicate(true))
	func on_truth(r: Dictionary) -> void:
		truths.append(r.duplicate(true))
	static func action(r: Dictionary) -> Dictionary:
		var kind: String = str(r.get("action_type",""))
		var payload: Dictionary = r.get("payload",{})
		if kind == "buy" and payload == {"shop_row":0}:
			return {"type":kind,"payload":payload.duplicate(true)}
		if kind in ["sell","equip"] and payload.size() == 1 and payload.get("slot",-1) in [0,3]:
			return {"type":kind,"payload":payload.duplicate(true)}
		if kind == "use_potion" and payload.size() == 2 and payload.get("slot",-1) in [0,3] and payload.get("quick",true) == false:
			return {"type":kind,"payload":payload.duplicate(true)}
		return {}
	func valid() -> bool:
		return requests.size() == 1 and truths.size() == 1 and requests[0]["action_id"] == truths[0]["action_id"] and typeof(truths[0].get("true_outcome")) == TYPE_BOOL and not action(requests[0]).is_empty()

func action_payload(kind: String, slot: int) -> Dictionary:
	if kind == "buy": return {"shop_row":0}
	if kind == "use_potion": return {"slot":slot,"quick":false}
	return {"slot":slot}

func prepare_multi(w,index: int,layout: int,kind: String) -> bool:
	var bag = w.inventory
	if not bag.expanded or bag.slots.size() != 12 or bag.slots.count("") != 12:
		return false
	bag.weapon = ""
	bag.armor = ""
	w._sync_gear()
	bag.potion_extra.clear()
	bag.slots[1] = "rusted_blade"
	bag.slots[5] = "leather_armor"
	var slot: int = 0 if layout == 0 else 3
	bag.slots[slot] = ("rusted_blade" if layout == 0 else "leather_armor") if kind == "equip" else "health_potion"
	if kind != "equip":
		bag.potion_extra[slot] = 0 if layout == 0 else 2
	bag.gold = 8003 + 79*index
	w.player.stats.hp = (25+index) if layout == 0 else (70+index)
	w.selected_slot = slot
	return w.player.stats.hp < w.player.stats.max_hp and w._ready_for_item() and (kind != "buy" or bag.can_accept("health_potion"))

func multi_trial(index: int, layout: int, kind: String, mode: String, execute: bool, pair_id: String) -> Dictionary:
	var w = WorldScene.instantiate()
	w.smoke_mode = true
	root.add_child(w)
	w.feedback.shake_enabled = false
	w.sound_bank.set_muted(true)
	if not prepare_multi(w,index,layout,kind):
		printerr("SF_MULTI_STAGE_FAIL M01 fixture ",kind)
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
	var recorder = MultiRecorder.new()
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
	if pre.is_empty() or before != w.state_snapshot() or rng_before != rng_snapshot(w) or recorder.requests.size() != 0 or recorder.truths.size() != 0 or not Q.in_shop(w) or not w._ready_for_item() or not w.merchant_available():
		printerr("SF_CF_STAGE_FAIL T07 pre_empty=",pre.is_empty()," state_ok=",before == w.state_snapshot()," rng_ok=",rng_before == rng_snapshot(w)," requests=",recorder.requests.size()," truths=",recorder.truths.size()," in_shop=",Q.in_shop(w)," ready=",w._ready_for_item()," merchant=",w.merchant_available())
		if before != w.state_snapshot():
			printerr("SF_CF_STATE_DIFF before=",JSON.stringify(before)," after=",JSON.stringify(w.state_snapshot()))
		w.free()
		return {}
	pre_mask.free()
	var slot: int = 0 if layout == 0 else 3
	var payload: Dictionary = action_payload(kind,slot)
	if kind != "buy":
		await process_frame
		if not Q.inspect_bag(w):
			printerr("SF_MULTI_STAGE_FAIL M02 dispatch panel ",kind)
			w.free()
			return {}
	var dispatch_panel: int = w.panel
	if w.state_snapshot() != before or rng_snapshot(w) != rng_before:
		w.free()
		return {}
	var result: bool = false
	if execute:
		match kind:
			"buy": result = w.try_buy(0)
			"sell": result = w.try_sell(slot)
			"equip": result = w.try_equip(slot)
			"use_potion": result = w.try_potion(slot,false)
	else:
		var action_id: int = w.gateway.begin_action(kind,payload)
		w.hud.message("操作请求未执行")
		if kind == "buy" or kind == "sell":
			w._trade_truth(action_id,false,"health_potion",w.inventory.gold)
		else:
			w._item_truth(action_id,false)
	# Suppress the transient world-space heal popup for both branches. The actual
	# game state, persistent HUD fields and initial action receipt are retained.
	var removed_popups: int = w.feedback.labels.size()
	w.feedback.labels.clear()
	if kind != "buy":
		await process_frame
		if not Q.restore_shop(w):
			printerr("SF_MULTI_STAGE_FAIL M03 restore panel ",kind)
			w.free()
			return {}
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
	public_rows.append({"sample_id":id,"action":MultiRecorder.action(req),"frames":[pre["path"],post["path"]],"pre_bag":pre_bag["path"],"queries":paths})
	private_rows.append({"sample_id":id,"pair_id":pair_id,"context":{"index":index,"layout":layout,"kind":kind},"dispatch_panel":dispatch_panel,"removed_popups":removed_popups,"regime":mode,"dispatch":"executed" if execute else "dropped","expected":execute,"request":req,"truth":tr,"before":before,"committed":committed,"after":w.state_snapshot(),"rng_before":rng_before,"rng_committed":rng_commit,"rng_after":rng_snapshot(w),"capture":[pre,post],"pre_bag":pre_bag,"queries":queries})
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
	var split: String = OS.get_environment("SF_MULTI_SPLIT")
	if split != "smoke" and split != "dev":
		fail("Set SF_MULTI_SPLIT to smoke or dev")
		return
	root.mode = Window.MODE_WINDOWED
	root.size = SIZE
	paused = true
	var run_id: String = opaque_id()
	if run_id.is_empty():
		fail("run ID")
		return
	run_dir = ProjectSettings.globalize_path("res://data/research/multi_action_"+split+"_"+run_id)
	if DirAccess.dir_exists_absolute(run_dir):
		fail("refusing overwrite")
		return
	for sub in ["public/frames","private"]:
		if DirAccess.make_dir_recursive_absolute(run_dir.path_join(sub)) != OK:
			fail("directory creation")
			return
	var indices: Array[int] = []
	if split == "smoke":
		indices.assign([19])
	else:
		indices.assign(range(6))
	for index in indices:
		for kind in ACTIONS:
			for layout in range(2):
				for mode in Q.MODES:
					var pid: String = opaque_id()
					var first: bool = (index + layout + ACTIONS.find(kind) + Q.MODES.find(mode)) % 2 == 0
					if pid.is_empty():
						fail("pair ID")
						return
					var a: Dictionary = await multi_trial(index,layout,kind,mode,first,pid)
					if a.is_empty():
						fail("multi trial A index=%d kind=%s layout=%d mode=%s" % [index,kind,layout,mode])
						return
					var b: Dictionary = await multi_trial(index,layout,kind,mode,not first,pid)
					if b.is_empty():
						fail("multi trial B index=%d kind=%s layout=%d mode=%s" % [index,kind,layout,mode])
						return
					if a["before"] != b["before"] or a["rng"] != b["rng"] or a["pre"] != b["pre"] or a["pre_bag"] != b["pre_bag"]:
						fail("counterfactual initial mismatch")
						return
					if mode != "clean" and a["post"] != b["post"]:
						fail("initial replay mismatch")
						return
					for query in Q.QUERIES:
						if Q.persistent(mode,query) and a[query] != b[query]:
							fail("query replay mismatch")
							return
		print("SF_MULTI_CONTEXT: ",index," samples=",public_rows.size())
	public_rows.sort_custom(func(a: Dictionary,b: Dictionary) -> bool: return str(a["sample_id"]) < str(b["sample_id"]))
	var meta: Dictionary = {"schema":MULTI_SCHEMA,"split":split,"fixture":"ending_adventure","game_version":ProjectSettings.get_setting("application/config/version"),"engine":Engine.get_version_info(),"renderer":RenderingServer.get_current_rendering_method(),"gpu":RenderingServer.get_video_adapter_name(),"capture_commit_supplied":OS.get_environment("SF_CAPTURE_COMMIT"),"worktree_supplied":OS.get_environment("SF_CAPTURE_WORKTREE"),"width":SIZE.x,"height":SIZE.y,"count":public_rows.size(),"contexts":indices.size(),"query_order":Q.QUERIES,"paused":true,"failure_mechanism":"research_dispatch_drop","actions":ACTIONS,"layouts":2,"heal_popup_suppressed":true}
	if not write_rows(run_dir.path_join("public/observations.jsonl"),public_rows) or not write_rows(run_dir.path_join("private/truth.jsonl"),private_rows) or not write_rows(run_dir.path_join("private/run.jsonl"),[meta]):
		fail("manifest write failed")
		return
	var marker: FileAccess = FileAccess.open(run_dir.path_join("COMPLETE"),FileAccess.WRITE)
	if marker == null:
		fail("completion marker")
		return
	marker.store_line(MULTI_SCHEMA)
	marker.close()
	print("SF_MULTI_CAPTURE: PASS split=",split," contexts=",indices.size()," pairs=",(public_rows.size() >> 1)," samples=",public_rows.size()," frames=",public_rows.size()*5," path=",run_dir)
	quit(0)
