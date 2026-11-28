extends "res://tools/deploy/research_showcase.gd"
# Diagnostic-only entrypoint. Existing condition checks, capture and dispatch order retained.
func diagnostic_failure(code: String, condition: String) -> void:
	var accepted_count: int = client.accepted.size()
	print("SF_UI_DIAG_FAILURE code=",code," condition=",condition," root_size=",root.size," root_focus=",root.has_focus()," dashboard_visible=",dashboard.visible if is_instance_valid(dashboard) else false," accepted=",accepted_count," next_frame=",client.status.get("next_frame")," dispatched=",dispatched," error=",client.last_error)
	if is_instance_valid(world) and is_instance_valid(world.player):
		print("SF_UI_DIAG_PANEL shop=",Q.in_shop(world)," inventory_open=",world.player.inventory_open," panel=",world.panel," shop_key_pressed=",Input.is_action_pressed(&"shop"))

func render_submit(frame: String) -> bool:
	redraw_tree(world)
	await process_frame
	await RenderingServer.frame_post_draw
	var started: int = Time.get_ticks_usec()
	var image: Image = root.get_texture().get_image()
	if image == null or image.is_empty() or image.get_size() != SIZE:
		print("SF_UI_DIAG_IMAGE expected=",SIZE," actual=",image.get_size() if image != null else Vector2i.ZERO)
		diagnostic_failure("R01", "if image == null or image.is_empty() or image.get_size() != SIZE:")
		return false
	image.convert(Image.FORMAT_RGB8)
	var data: PackedByteArray = image.save_png_to_buffer()
	if data.is_empty():
		diagnostic_failure("R02", "if data.is_empty():")
		return false
	var hash: HashingContext = HashingContext.new()
	hash.start(HashingContext.HASH_SHA256)
	hash.update(data)
	var record: Dictionary = {"frame":frame,"png_sha256":hash.finish().hex_encode(),"bytes":data.size(),"capture_us":started,"encode_end_us":Time.get_ticks_usec()}
	if not (await client.submit(frame,data)):
		diagnostic_failure("R03", "if not (await client.submit(frame,data)):")
		return false
	frame_rows.append(record)
	return true


func run_action(kind: String, layout: int) -> Dictionary:
	frame_rows.clear()
	dispatched = false
	if is_instance_valid(world):
		world.free()
	world = WorldScene.instantiate()
	world.smoke_mode = true
	root.add_child(world)
	world.feedback.shake_enabled = false
	world.sound_bank.set_muted(true)
	# New fixture context 20, not historical holdout/smoke; no model fitting.
	if not prepare_semantic(world,20,layout,kind):
		diagnostic_failure("T01", "if not prepare_semantic(world,20,layout,kind):")
		return {}
	world.player.global_position = World.MERCHANT
	if not world.try_interact():
		diagnostic_failure("T02", "if not world.try_interact():")
		return {}
	world.update_exploration_camera()
	var camera: Camera2D = world.get_node("WorldCamera")
	camera.make_current()
	camera.force_update_scroll()
	var slot: int = target_slot(layout)
	var request: Dictionary = {"type":kind,"payload":action_payload(kind,slot)}
	var recorder = SemanticRecorder.new()
	recorder.expected_action = request
	world.gateway.observation_event.connect(recorder.on_request)
	world.gateway.truth_record.connect(recorder.on_truth)
	world.gateway.enabled = true
	var before: Dictionary = world.state_snapshot()
	var rng_before: Array[String] = rng_snapshot(world)
	var start: int = Time.get_ticks_usec()
	if not (await client.begin(request)):
		diagnostic_failure("T03", "if not (await client.begin(request)):")
		return {}
	var session_id: String = client.sid
	var layer: CanvasLayer = CanvasLayer.new()
	layer.layer = 100
	world.add_child(layer)
	var mask = Fault.new()
	layer.add_child(mask)
	if not mask.configure("receipt_missing",0,0):
		diagnostic_failure("T04", "if not mask.configure(\"receipt_missing\",0,0):")
		return {}
	await process_frame
	print("SF_UI_DIAG_PRE_BAG root_size=",root.size," focus=",root.has_focus()," shop=",Q.in_shop(world)," key_pressed=",Input.is_action_pressed(&"shop"))
	if not Q.inspect_bag(world) or not (await render_submit("pre_bag")):
		diagnostic_failure("T05", "if not Q.inspect_bag(world) or not (await render_submit(\"pre_bag\")):")
		return {}
	await process_frame
	if not Q.restore_shop(world) or not (await render_submit("pre_shop")):
		diagnostic_failure("T06", "if not Q.restore_shop(world) or not (await render_submit(\"pre_shop\")):")
		return {}
	print("SF_UI_DIAG_PRE_DISPATCH snapshot_equal=",before == world.state_snapshot()," rng_equal=",rng_before == rng_snapshot(world)," request_count=",recorder.requests.size()," truth_count=",recorder.truths.size())
	if before != world.state_snapshot() or rng_before != rng_snapshot(world) or not recorder.requests.is_empty() or not recorder.truths.is_empty():
		diagnostic_failure("T07", "if before != world.state_snapshot() or rng_before != rng_snapshot(world) or not recorder.requests.is_empty() or not recorder.truths.is_empty():")
		return {}
	if client.status.get("next_frame") != "post_shop":
		diagnostic_failure("T08", "if client.status.get(\"next_frame\") != \"post_shop\":")
		return {}
	# The actual game action is executed exactly once, only after pre-observations.
	if kind != "buy":
		await process_frame
		if not Q.inspect_bag(world):
			diagnostic_failure("T09", "if not Q.inspect_bag(world):")
			return {}
	var actual: bool = false
	var dispatch_us: int = Time.get_ticks_usec()
	dispatched = true
	match kind:
		"buy": actual = world.try_buy(0)
		"sell": actual = world.try_sell(slot)
		"equip": actual = world.try_equip(slot)
		"use_potion": actual = world.try_potion(slot,false)
	world.hud.message("操作请求已提交")
	world.feedback.labels.clear()
	if kind != "buy":
		await process_frame
		if not Q.restore_shop(world):
			diagnostic_failure("T10", "if not Q.restore_shop(world):")
			return {}
	if not recorder.valid() or bool(recorder.truths[0]["true_outcome"]) != actual:
		diagnostic_failure("T11", "if not recorder.valid() or bool(recorder.truths[0][\"true_outcome\"]) != actual:")
		return {}
	var committed: Dictionary = world.state_snapshot()
	var rng_commit: Array[String] = rng_snapshot(world)
	if not (await render_submit("post_shop")):
		diagnostic_failure("T12", "if not (await render_submit(\"post_shop\")):")
		return {}
	while client.status.get("state") == "waiting":
		var query: String = client.status.get("next_frame","")
		await process_frame
		if not Q.in_shop(world):
			diagnostic_failure("T13", "if not Q.in_shop(world):")
			return {}
		if query == "inspect_bag":
			if not Q.inspect_bag(world) or not (await render_submit(query)):
				diagnostic_failure("T14", "if not Q.inspect_bag(world) or not (await render_submit(query)):")
				return {}
			await process_frame
			if not Q.restore_shop(world):
				diagnostic_failure("T15", "if not Q.restore_shop(world):")
				return {}
		elif query == "refresh_shop":
			if not Q.refresh_shop(world) or not (await render_submit(query)):
				diagnostic_failure("T16", "if not Q.refresh_shop(world) or not (await render_submit(query)):")
				return {}
		else:
			diagnostic_failure("T17", "else:")
			return {}
		if committed != world.state_snapshot() or rng_commit != rng_snapshot(world) or not recorder.valid():
			diagnostic_failure("T18", "if committed != world.state_snapshot() or rng_commit != rng_snapshot(world) or not recorder.valid():")
			return {}
	var end: int = Time.get_ticks_usec()
	if client.status.get("state") != "done" or committed != world.state_snapshot() or rng_commit != rng_snapshot(world) or not recorder.valid():
		diagnostic_failure("T19", "if client.status.get(\"state\") != \"done\" or committed != world.state_snapshot() or rng_commit != rng_snapshot(world) or not recorder.valid():")
		return {}
	var final: Dictionary = client.status.duplicate(true)
	var row: Dictionary = {"session_id":session_id,"kind":kind,"layout":layout,"context":20,"action":int(final["action"]),"actual":actual,"dispatch_count":recorder.requests.size(),"start_us":start,"dispatch_us":dispatch_us,"end_us":end,"http_us":client.http_us,"requests":client.requests,"engine_ns":int(final["processing_ns"]),"frames":frame_rows.duplicate(true),"bag_queries":int(final["bag_queries"]),"shop_queries":int(final["shop_queries"]),"prebag_reads":int(final["prebag_reads"]),"observation_cost":float(final["observation_cost"])}
	if not (await client.release()):
		diagnostic_failure("T20", "if not (await client.release()):")
		return {}
	layer.free()
	world.gateway.enabled = false
	world.hud.message("视觉验证："+DECISIONS[row["action"]])
	redraw_tree(world)
	return row


func _run() -> void:
	if DisplayServer.get_name() == "headless":
		fail("Showcase requires real rendering")
		return
	var args: PackedStringArray = OS.get_cmdline_user_args()
	if "--windows" in args and "--linux" in args:
		fail("Select only one backend")
		return
	backend = "windows" if "--windows" in args else "linux"
	audit_mode = "--verify-ui" in args
	root.mode = Window.MODE_WINDOWED
	root.size = SIZE
	root.unresizable = true
	root.title = "暗影陨落 - 独立商店观测画面"
	paused = true
	client = WinClient.new() if backend == "windows" else Client.new()
	root.add_child(client)
	if not (await client.health()):
		fail("Showcase API unavailable: " + client.last_error)
		return
	if not (await preview_shop()):
		fail("Showcase preview setup failed")
		return
	build_menu()
	await process_frame
	if dashboard.is_embedded():
		fail("Showcase control window must be native")
		return
	print("SF_SHOWCASE_READY backend=",backend," native=true")
	layout_select.select(0)
	await manual_action("buy")
	if last_row.is_empty() or not last_row["actual"]:
		fail("Showcase diagnostic transaction failed")
		return
	print("SF_SHOWCASE_DIAGNOSTIC: PASS one_case=true; not formal UI acceptance")
	quit(0)
