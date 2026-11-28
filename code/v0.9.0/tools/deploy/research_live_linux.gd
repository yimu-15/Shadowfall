extends "res://tools/research_semantic_holdout.gd"
# Opt-in paused merchant sandbox. Never uses a saved player game or old frames.
const Client = preload("res://tools/deploy/godot_linux_client.gd")
const DEMO_SCHEMA := "sf-p6-003-godot-live-v1"
const NAMES := {"buy":"购买药水","sell":"出售药水","equip":"穿戴装备","use_potion":"使用药水"}
const DECISIONS := {0:"确认失败",1:"确认成功",2:"证据不足，拒识"}
var client
var world
var panel_ui: CanvasLayer
var result_label: Label
var busy: bool = false
var demo_rows: Array[Dictionary] = []
var frame_rows: Array[Dictionary] = []
var layout_select: OptionButton
var dispatched: bool = false

func render_submit(frame: String) -> bool:
	redraw_tree(world)
	await process_frame
	await RenderingServer.frame_post_draw
	var started: int = Time.get_ticks_usec()
	var image: Image = root.get_texture().get_image()
	if image == null or image.is_empty() or image.get_size() != SIZE:
		return false
	image.convert(Image.FORMAT_RGB8)
	var data: PackedByteArray = image.save_png_to_buffer()
	if data.is_empty():
		return false
	var hash: HashingContext = HashingContext.new()
	hash.start(HashingContext.HASH_SHA256)
	hash.update(data)
	var record: Dictionary = {"frame":frame,"png_sha256":hash.finish().hex_encode(),"bytes":data.size(),"capture_us":started,"encode_end_us":Time.get_ticks_usec()}
	if not (await client.submit(frame,data)):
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
		return {}
	world.player.global_position = World.MERCHANT
	if not world.try_interact():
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
		return {}
	var session_id: String = client.sid
	var layer: CanvasLayer = CanvasLayer.new()
	layer.layer = 100
	world.add_child(layer)
	var mask = Fault.new()
	layer.add_child(mask)
	if not mask.configure("receipt_missing",0,0):
		return {}
	await process_frame
	if not Q.inspect_bag(world) or not (await render_submit("pre_bag")):
		return {}
	await process_frame
	if not Q.restore_shop(world) or not (await render_submit("pre_shop")):
		return {}
	if before != world.state_snapshot() or rng_before != rng_snapshot(world) or not recorder.requests.is_empty() or not recorder.truths.is_empty():
		return {}
	if client.status.get("next_frame") != "post_shop":
		return {}
	# The actual game action is executed exactly once, only after pre-observations.
	if kind != "buy":
		await process_frame
		if not Q.inspect_bag(world):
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
			return {}
	if not recorder.valid() or bool(recorder.truths[0]["true_outcome"]) != actual:
		return {}
	var committed: Dictionary = world.state_snapshot()
	var rng_commit: Array[String] = rng_snapshot(world)
	if not (await render_submit("post_shop")):
		return {}
	while client.status.get("state") == "waiting":
		var query: String = client.status.get("next_frame","")
		await process_frame
		if not Q.in_shop(world):
			return {}
		if query == "inspect_bag":
			if not Q.inspect_bag(world) or not (await render_submit(query)):
				return {}
			await process_frame
			if not Q.restore_shop(world):
				return {}
		elif query == "refresh_shop":
			if not Q.refresh_shop(world) or not (await render_submit(query)):
				return {}
		else:
			return {}
		if committed != world.state_snapshot() or rng_commit != rng_snapshot(world) or not recorder.valid():
			return {}
	var end: int = Time.get_ticks_usec()
	if client.status.get("state") != "done" or committed != world.state_snapshot() or rng_commit != rng_snapshot(world) or not recorder.valid():
		return {}
	var final: Dictionary = client.status.duplicate(true)
	var row: Dictionary = {"session_id":session_id,"kind":kind,"layout":layout,"context":20,"action":int(final["action"]),"actual":actual,"dispatch_count":recorder.requests.size(),"start_us":start,"dispatch_us":dispatch_us,"end_us":end,"http_us":client.http_us,"requests":client.requests,"engine_ns":int(final["processing_ns"]),"frames":frame_rows.duplicate(true),"bag_queries":int(final["bag_queries"]),"shop_queries":int(final["shop_queries"]),"prebag_reads":int(final["prebag_reads"]),"observation_cost":float(final["observation_cost"])}
	if not (await client.release()):
		return {}
	layer.free()
	world.gateway.enabled = false
	world.hud.message("视觉验证："+DECISIONS[row["action"]])
	redraw_tree(world)
	return row

func execute_demo(kind: String, layout: int) -> Dictionary:
	var row: Dictionary = await run_action(kind,layout)
	if row.is_empty():
		var reason: String = client.last_error
		var released: bool = await client.release()
		if is_instance_valid(world):
			world.free()
			world = null
		printerr("SF_GODOT_LIVE_ERROR dispatched=",dispatched," released=",released," reason=",reason)
		return {}
	print("SF_GODOT_LIVE_CASE ",JSON.stringify(row))
	return row

func manual_action(kind: String) -> void:
	if busy:
		return
	busy = true
	var layout: int = layout_select.selected
	panel_ui.hide()
	root.title = "暗影陨落 - 正在验证…"
	await process_frame
	var row: Dictionary = await execute_demo(kind,layout)
	if row.is_empty():
		result_label.text = "验证异常；" + ("游戏动作已尝试执行，未自动重试" if dispatched else "未执行游戏动作")
	else:
		result_label.text = "%s：%s｜%.1f ms\n下一次操作将重置演示场景。" % [NAMES[kind],DECISIONS[row["action"]],float(row["end_us"]-row["start_us"])/1000.0]
	root.title = "暗影陨落 - 实时视觉验证演示"
	panel_ui.show()
	busy = false

func build_menu() -> void:
	panel_ui = CanvasLayer.new()
	panel_ui.layer = 150
	panel_ui.process_mode = Node.PROCESS_MODE_ALWAYS
	root.add_child(panel_ui)
	var panel_box: PanelContainer = PanelContainer.new()
	panel_box.position = Vector2(8,8)
	panel_box.custom_minimum_size = Vector2(445,0)
	panel_ui.add_child(panel_box)
	var items: VBoxContainer = VBoxContainer.new()
	items.add_theme_constant_override("separation",2)
	panel_box.add_child(items)
	var title_label: Label = Label.new()
	title_label.text = "实时视觉验证 · 独立商店演示"
	items.add_child(title_label)
	var buttons: HBoxContainer = HBoxContainer.new()
	items.add_child(buttons)
	layout_select = OptionButton.new()
	for i in range(4):
		layout_select.add_item("布局 %d" % i)
	buttons.add_child(layout_select)
	for kind in ACTIONS:
		var button: Button = Button.new()
		button.text = NAMES[kind]
		button.pressed.connect(manual_action.bind(kind))
		buttons.add_child(button)
	result_label = Label.new()
	result_label.text = "选择布局与动作；不会读取或写入玩家存档。"
	items.add_child(result_label)
	for node in [title_label,result_label,layout_select]:
		node.add_theme_font_override("font",preload("res://assets/fonts/zh_cn_system.tres"))
		node.add_theme_font_size_override("font_size",10)
	for node in buttons.get_children():
		node.add_theme_font_override("font",preload("res://assets/fonts/zh_cn_system.tres"))
		node.add_theme_font_size_override("font_size",10)

func _run() -> void:
	if DisplayServer.get_name() == "headless":
		fail("P6-003 requires real rendering")
		return
	root.mode = Window.MODE_WINDOWED
	root.size = SIZE
	paused = true
	client = Client.new()
	root.add_child(client)
	if not (await client.health()):
		fail("P6-003 API unavailable or provenance mismatch: " + client.last_error)
		return
	if "--demo" in OS.get_cmdline_user_args():
		build_menu()
		return
	# 8 real successful game actions, seen and novel layouts. No injected faults.
	for kind in ACTIONS:
		for layout in [0,2]:
			var row: Dictionary = await execute_demo(kind,layout)
			if row.is_empty() or not row["actual"]:
				fail("P6-003 smoke failed: " + kind)
				return
			demo_rows.append(row)
	var id: String = opaque_id()
	run_dir = ProjectSettings.globalize_path("res://data/research/godot_linux_live_runs/run_"+id)
	if id.is_empty() or DirAccess.dir_exists_absolute(run_dir) or DirAccess.make_dir_recursive_absolute(run_dir) != OK:
		fail("P6-003 output directory")
		return
	if not write_rows(run_dir.path_join("sessions.jsonl"),demo_rows):
		fail("P6-003 report write")
		return
	var report: Dictionary = {"protocol":DEMO_SCHEMA,"endpoint":Client.BASE,"freeze_sha256":Client.FREEZE,"api_sha256":Client.API_SHA,"live_sha256":Client.LIVE_SHA,"sessions":demo_rows.size(),"sessions_sha256":FileAccess.get_sha256(run_dir.path_join("sessions.jsonl")),"engine":Engine.get_version_info(),"gpu":RenderingServer.get_video_adapter_name(),"renderer":RenderingServer.get_current_rendering_method(),"note":"Paused live rendered merchant fixture, no faults, no saved game, actual action result used only for engineering audit. Timing includes render waits, PNG encoding and HTTP, excludes setup and DELETE."}
	if not write_rows(run_dir.path_join("report.json"),[report]):
		fail("P6-003 report write")
		return
	var marker: FileAccess = FileAccess.open(run_dir.path_join("COMPLETE"),FileAccess.WRITE)
	if marker == null:
		fail("P6-003 marker")
		return
	marker.store_line(DEMO_SCHEMA)
	marker.close()
	print("SF_GODOT_LINUX_LIVE: PASS sessions=8 path=",run_dir)
	quit(0)
