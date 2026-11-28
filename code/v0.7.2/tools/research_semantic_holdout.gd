extends "res://tools/research_multi_action.gd"
# Synthetic authority-side interventions; never modify normal game scripts.
const SEM_SCHEMA: String = "sf-semantic-holdout-1"
const ARMS: Array[String] = ["success","dropped","partial","wrong","nuisance"]

# Holdout-specific request validation; historical recorder remains unchanged.
class SemanticRecorder extends RefCounted:
	var requests: Array[Dictionary] = []
	var truths: Array[Dictionary] = []
	var expected_action: Dictionary = {}
	func on_request(r: Dictionary) -> void:
		requests.append(r.duplicate(true))
	func on_truth(r: Dictionary) -> void:
		truths.append(r.duplicate(true))
	static func action(r: Dictionary) -> Dictionary:
		if typeof(r.get("action_type")) != TYPE_STRING or typeof(r.get("payload")) != TYPE_DICTIONARY:
			return {}
		var kind: String = r["action_type"]
		var payload: Dictionary = r.get("payload",{})
		if kind == "buy" and payload == {"shop_row":0} and typeof(payload.get("shop_row")) == TYPE_INT:
			return {"type":kind,"payload":payload.duplicate(true)}
		if kind in ["sell","equip"] and payload.size() == 1 and typeof(payload.get("slot")) == TYPE_INT and payload.get("slot",-1) in [0,3,2,6]:
			return {"type":kind,"payload":payload.duplicate(true)}
		if kind == "use_potion" and payload.size() == 2 and typeof(payload.get("slot")) == TYPE_INT and payload.get("slot",-1) in [0,3,2,6] and typeof(payload.get("quick")) == TYPE_BOOL and payload.get("quick",true) == false:
			return {"type":kind,"payload":payload.duplicate(true)}
		return {}
	func valid() -> bool:
		return requests.size() == 1 and truths.size() == 1 and typeof(requests[0].get("action_id")) == TYPE_INT and requests[0].get("action_id") == truths[0].get("action_id") and typeof(truths[0].get("true_outcome")) == TYPE_BOOL and not action(requests[0]).is_empty() and action(requests[0]) == expected_action

func target_slot(layout: int) -> int:
	return int([0,3,2,6][layout])

func intervene(w, kind: String, slot: int, arm: String) -> bool:
	var bag = w.inventory
	if arm == "dropped": return true
	if arm == "nuisance":
		if kind == "use_potion": bag.gold += 1
		else: w.player.stats.hp += 1
		return true
	if arm == "partial":
		match kind:
			"buy": bag.gold -= 10
			"sell": bag.gold += 5
			"equip": return bag.remove_one(slot)
			"use_potion": w.player.stats.heal(35)
			_: return false
		return true
	if arm == "wrong":
		match kind:
			"buy":
				if not bag.accept_loot("health_potion",0): return false
				bag.gold -= 5
			"sell":
				if not bag.remove_one(slot): return false
				bag.gold += 10
			"equip":
				var wrong_slot: int = 5 if slot == 0 or slot == 2 else 1
				if not bag.equip(wrong_slot): return false
				w._sync_gear()
			"use_potion": return bag.remove_one(slot)
			_: return false
		return true
	return false

func prepare_semantic(w,index: int,layout: int,kind: String) -> bool:
	var bag = w.inventory
	if not bag.expanded or bag.slots.size() != 12 or bag.slots.count("") != 12:
		return false
	bag.weapon = ""
	bag.armor = ""
	w._sync_gear()
	bag.potion_extra.clear()
	bag.slots[1] = "rusted_blade"
	bag.slots[5] = "leather_armor"
	var slot: int = target_slot(layout)
	bag.slots[slot] = ("rusted_blade" if layout % 2 == 0 else "leather_armor") if kind == "equip" else "health_potion"
	if kind != "equip":
		bag.potion_extra[slot] = int([0,2,1,3][layout])
	bag.gold = 11003 + 79*index
	w.player.stats.hp = int([25,70,40,60][layout]) + index
	w.selected_slot = slot
	return w.player.stats.hp < w.player.stats.max_hp and w._ready_for_item() and (kind != "buy" or bag.can_accept("health_potion"))

func semantic_trial(index: int, layout: int, kind: String, mode: String, arm: String, pair_id: String) -> Dictionary:
	var w = WorldScene.instantiate()
	w.smoke_mode = true
	root.add_child(w)
	w.feedback.shake_enabled = false
	w.sound_bank.set_muted(true)
	if not prepare_semantic(w,index,layout,kind):
		printerr("SF_SEM_HOLD_STAGE_FAIL M01 fixture ",kind)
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
	var recorder = SemanticRecorder.new()
	recorder.expected_action = {"type":kind,"payload":action_payload(kind,target_slot(layout))}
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
	var slot: int = target_slot(layout)
	var payload: Dictionary = action_payload(kind,slot)
	if kind != "buy":
		await process_frame
		if not Q.inspect_bag(w):
			printerr("SF_SEM_HOLD_STAGE_FAIL M02 dispatch panel ",kind)
			w.free()
			return {}
	var dispatch_panel: int = w.panel
	if w.state_snapshot() != before or rng_snapshot(w) != rng_before:
		w.free()
		return {}
	var result: bool = false
	var execute: bool = arm == "success"
	if execute:
		match kind:
			"buy": result = w.try_buy(0)
			"sell": result = w.try_sell(slot)
			"equip": result = w.try_equip(slot)
			"use_potion": result = w.try_potion(slot,false)
	else:
		var action_id: int = w.gateway.begin_action(kind,payload)
		if not intervene(w,kind,slot,arm):
			w.free()
			return {}
		if kind == "buy" or kind == "sell":
			w._trade_truth(action_id,false,"health_potion",int(before["gold"]))
		else:
			w._item_truth(action_id,false)
	w.hud.message("操作请求已提交")
	# Suppress the transient world-space heal popup for both branches. The actual
	# game state and persistent HUD fields are retained; all receipts are masked.
	var removed_popups: int = w.feedback.labels.size()
	w.feedback.labels.clear()
	if kind != "buy":
		await process_frame
		if not Q.restore_shop(w):
			printerr("SF_SEM_HOLD_STAGE_FAIL M03 restore panel ",kind)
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
	if not fault.configure("receipt_missing" if mode == "clean" else "stale_frame",0,0,prior):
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
	public_rows.append({"sample_id":id,"action":SemanticRecorder.action(req),"frames":[pre["path"],post["path"]],"pre_bag":pre_bag["path"],"queries":paths})
	private_rows.append({"sample_id":id,"pair_id":pair_id,"context":{"index":index,"layout":layout,"kind":kind},"dispatch_panel":dispatch_panel,"removed_popups":removed_popups,"regime":mode,"dispatch":arm,"expected":execute,"request":req,"truth":tr,"before":before,"committed":committed,"after":w.state_snapshot(),"rng_before":rng_before,"rng_committed":rng_commit,"rng_after":rng_snapshot(w),"capture":[pre,post],"pre_bag":pre_bag,"queries":queries})
	w.gateway.enabled = false
	w.free()
	await process_frame
	return {"pre":pre["rgb_sha256"],"pre_bag":pre_bag["rgb_sha256"],"post":post["rgb_sha256"],"inspect_bag":queries["inspect_bag"]["frame"]["rgb_sha256"],"refresh_shop":queries["refresh_shop"]["frame"]["rgb_sha256"],"before":before,"rng":rng_before}

func _run() -> void:
	if OS.get_environment("SF_SEM_FREEZE_SHA").length() != 64:
		fail("Frozen policy fingerprint required")
		return
	if OS.get_environment("SF_CAPTURE_WORKTREE") != "clean" or OS.get_environment("SF_CAPTURE_COMMIT").length() != 40:
		fail("Clean committed capture required")
		return
	if DisplayServer.get_name() == "headless":
		fail("Real rendered frames required")
		return
	var split: String = OS.get_environment("SF_SEM_HOLDOUT_SPLIT")
	if split != "smoke" and split != "holdout":
		fail("Set SF_SEM_HOLDOUT_SPLIT to smoke or holdout")
		return
	root.mode = Window.MODE_WINDOWED
	root.size = SIZE
	paused = true
	var run_id: String = opaque_id()
	if run_id.is_empty():
		fail("run ID")
		return
	run_dir = ProjectSettings.globalize_path("res://data/research/semantic_holdout_"+split+"_"+run_id)
	if DirAccess.dir_exists_absolute(run_dir):
		fail("refusing overwrite")
		return
	for sub in ["public/frames","private"]:
		if DirAccess.make_dir_recursive_absolute(run_dir.path_join(sub)) != OK:
			fail("directory creation")
			return
	var indices: Array[int] = []
	if split == "smoke":
		indices.assign([18])
	else:
		indices.assign(range(6,18))
	for index in indices:
		for kind in ACTIONS:
			for layout in range(4):
				for mode in Q.MODES:
					var pid: String = opaque_id()
					var offset: int = (index + layout + ACTIONS.find(kind) + Q.MODES.find(mode)) % ARMS.size()
					if pid.is_empty():
						fail("pair ID")
						return
					var reference: Dictionary = {}
					for j in range(ARMS.size()):
						var arm: String = ARMS[(offset+j)%ARMS.size()]
						var trial: Dictionary = await semantic_trial(index,layout,kind,mode,arm,pid)
						if trial.is_empty():
							fail("semantic trial index=%d kind=%s layout=%d mode=%s arm=%s" % [index,kind,layout,mode,arm])
							return
						if reference.is_empty():
							reference = trial
						else:
							for key in ["before","rng","pre","pre_bag"]:
								if reference[key] != trial[key]:
									fail("matched initial mismatch")
									return
							if mode != "clean" and reference["post"] != trial["post"]:
								fail("initial replay mismatch")
								return
							for query in Q.QUERIES:
								if Q.persistent(mode,query) and reference[query] != trial[query]:
									fail("query replay mismatch")
									return
		print("SF_SEM_HOLD_CONTEXT: ",index," samples=",public_rows.size())
	public_rows.sort_custom(func(a: Dictionary,b: Dictionary) -> bool: return str(a["sample_id"]) < str(b["sample_id"]))
	var meta: Dictionary = {"schema":SEM_SCHEMA,"freeze_sha256":OS.get_environment("SF_SEM_FREEZE_SHA"),"split":split,"fixture":"ending_adventure","game_version":ProjectSettings.get_setting("application/config/version"),"engine":Engine.get_version_info(),"renderer":RenderingServer.get_current_rendering_method(),"gpu":RenderingServer.get_video_adapter_name(),"capture_commit_supplied":OS.get_environment("SF_CAPTURE_COMMIT"),"worktree_supplied":OS.get_environment("SF_CAPTURE_WORKTREE"),"width":SIZE.x,"height":SIZE.y,"count":public_rows.size(),"contexts":indices.size(),"query_order":Q.QUERIES,"paused":true,"failure_mechanism":"research_semantic_intervention","actions":ACTIONS,"layouts":4,"heal_popup_suppressed":true,"arms":ARMS,"all_receipts_masked":true}
	if not write_rows(run_dir.path_join("public/observations.jsonl"),public_rows) or not write_rows(run_dir.path_join("private/truth.jsonl"),private_rows) or not write_rows(run_dir.path_join("private/run.jsonl"),[meta]):
		fail("manifest write failed")
		return
	var marker: FileAccess = FileAccess.open(run_dir.path_join("COMPLETE"),FileAccess.WRITE)
	if marker == null:
		fail("completion marker")
		return
	marker.store_line(SEM_SCHEMA)
	marker.close()
	print("SF_SEM_HOLD_CAPTURE: PASS split=",split," contexts=",indices.size()," matched_sets=",int(float(public_rows.size())/5.0)," samples=",public_rows.size()," frames=",public_rows.size()*5," path=",run_dir)
	quit(0)
