extends "res://tools/deploy/research_live_linux.gd"
# HOTFIX02: native dashboard without changing the root window flags or global embedding.
# Inherited transaction and RGB capture remain unchanged.
const WinClient = preload("res://tools/research/godot_semantic_client.gd")
const UIFont = preload("res://assets/fonts/zh_cn_system.tres")
var dashboard: Window
var status_line: Label
var timing_line: Label
var cost_line: Label
var path_line: Label
var last_row: Dictionary = {}
var backend: String = "linux"
var audit_mode: bool = false

func style_label(value: String, pixels: int, tint: Color) -> Label:
	var label: Label = Label.new()
	label.text = value
	label.add_theme_font_override("font",UIFont)
	label.add_theme_font_size_override("font_size",pixels)
	label.add_theme_color_override("font_color",tint)
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	return label

func style_button(button: Button) -> void:
	button.add_theme_font_override("font",UIFont)
	button.add_theme_font_size_override("font_size",18)
	button.custom_minimum_size = Vector2(0,42)
	button.size_flags_horizontal = Control.SIZE_EXPAND_FILL

func build_menu() -> void:
	# Native OS window: its contents are not part of root.get_texture().
	dashboard = Window.new()
	dashboard.visible = false
	dashboard.force_native = true
	dashboard.title = "Shadowfall · 科研验证控制台"
	dashboard.size = Vector2i(460,500)
	dashboard.min_size = Vector2i(440,480)
	dashboard.process_mode = Node.PROCESS_MODE_ALWAYS
	root.add_child(dashboard)
	dashboard.close_requested.connect(func():
		if not busy:
			quit(0)
	)
	var base: PanelContainer = PanelContainer.new()
	dashboard.add_child(base)
	base.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var bg: StyleBoxFlat = StyleBoxFlat.new()
	bg.bg_color = Color("17212e")
	bg.content_margin_left = 18
	bg.content_margin_right = 18
	bg.content_margin_top = 16
	bg.content_margin_bottom = 16
	base.add_theme_stylebox_override("panel",bg)
	var items: VBoxContainer = VBoxContainer.new()
	items.add_theme_constant_override("separation",9)
	base.add_child(items)
	items.add_child(style_label("暗影陨落 · 实时视觉验证",23,Color("e8d2a3")))
	items.add_child(style_label("后端：" + ("Linux Docker · 8766" if backend == "linux" else "Windows Native · 8765"),16,Color("a9c9dc")))
	items.add_child(style_label("独立商店场景 · 不读写玩家存档",15,Color("b7c4d0")))
	layout_select = OptionButton.new()
	for i in range(4):
		layout_select.add_item("观测布局 %d" % i)
	style_button(layout_select)
	layout_select.get_popup().add_theme_font_override("font",UIFont)
	layout_select.get_popup().add_theme_font_size_override("font_size",18)
	items.add_child(layout_select)
	var buttons: GridContainer = GridContainer.new()
	buttons.columns = 2
	buttons.add_theme_constant_override("h_separation",8)
	buttons.add_theme_constant_override("v_separation",8)
	items.add_child(buttons)
	for kind in ACTIONS:
		var button: Button = Button.new()
		button.text = NAMES[kind]
		style_button(button)
		button.pressed.connect(manual_action.bind(kind))
		buttons.add_child(button)
	items.add_child(HSeparator.new())
	status_line = style_label("验证结果：等待操作",21,Color("e8d2a3"))
	items.add_child(status_line)
	timing_line = style_label("交互耗时：—",17,Color("e3e9ef"))
	items.add_child(timing_line)
	cost_line = style_label("观测成本：—",17,Color("e3e9ef"))
	items.add_child(cost_line)
	path_line = style_label("观测帧：—",15,Color("b7c4d0"))
	items.add_child(path_line)
	result_label = style_label("每次操作重置场景；拒识表示证据不足，不等同操作失败。",15,Color("b7c4d0"))
	items.add_child(result_label)
	# Move only native windows, not the observation viewport size or canvas.
	var area: Rect2i = DisplayServer.screen_get_usable_rect(root.current_screen)
	if area.size.x >= SIZE.x + dashboard.size.x + 40:
		root.position = area.position + Vector2i(12,45)
		dashboard.position = area.position + Vector2i(SIZE.x+30,45)
	else:
		dashboard.position = area.position + Vector2i(24,65)
	dashboard.show()

func preview_shop() -> bool:
	# Reuse the exact fixture setup, without dispatching a transaction or starting an API session.
	world = WorldScene.instantiate()
	world.smoke_mode = true
	root.add_child(world)
	world.feedback.shake_enabled = false
	world.sound_bank.set_muted(true)
	if not prepare_semantic(world,20,0,"buy"):
		return false
	world.player.global_position = World.MERCHANT
	if not world.try_interact():
		return false
	world.update_exploration_camera()
	var camera: Camera2D = world.get_node("WorldCamera")
	camera.make_current()
	camera.force_update_scroll()
	redraw_tree(world)
	await process_frame
	await RenderingServer.frame_post_draw
	return true

func verify_geometry(stage: String) -> bool:
	# Set the root client size, not the captured image size. Allow OS resize events to settle.
	if root.mode != Window.MODE_WINDOWED:
		root.mode = Window.MODE_WINDOWED
	if root.size != SIZE:
		root.size = SIZE
	var consecutive: int = 0
	for attempt in range(12):
		await process_frame
		await RenderingServer.frame_post_draw
		var image: Image = root.get_texture().get_image()
		var observed: Vector2i = Vector2i.ZERO if image == null else image.get_size()
		print("SF_SHOWCASE_GEOMETRY stage=",stage," frame=",attempt," root=",root.size," rgb=",observed)
		if root.size == SIZE and observed == SIZE:
			consecutive += 1
			if consecutive == 2:
				print("SF_SHOWCASE_GEOMETRY: PASS stage=",stage)
				return true
		else:
			consecutive = 0
	printerr("SF_SHOWCASE_GEOMETRY_FAIL stage=",stage," expected=",SIZE)
	return false

func manual_action(kind: String) -> void:
	if busy:
		return
	busy = true
	last_row = {}
	dispatched = false
	var layout: int = layout_select.selected
	dashboard.hide()
	root.title = "暗影陨落 - 正在验证…"
	if not (await verify_geometry("before_"+kind+"_"+str(layout))):
		status_line.text = "观测尺寸异常：未执行游戏操作"
		status_line.add_theme_color_override("font_color",Color("f1a19a"))
		timing_line.text = "交互耗时：—"
		cost_line.text = "观测成本：—"
		path_line.text = "观测帧：—"
		result_label.text = "请保持游戏窗口原始尺寸，不要最大化或拖动改变大小。"
		root.title = "暗影陨落 - 独立商店观测画面"
		dashboard.show()
		busy = false
		return
	var row: Dictionary = await execute_demo(kind,layout)
	last_row = row
	if row.is_empty():
		status_line.text = "验证异常"
		status_line.add_theme_color_override("font_color",Color("f1a19a"))
		timing_line.text = "交互耗时：—"
		cost_line.text = "观测成本：—"
		path_line.text = "观测帧：—"
		result_label.text = "游戏动作已尝试执行，未自动重试" if dispatched else "未执行游戏动作"
	else:
		var action: int = int(row["action"])
		status_line.text = "%s：%s" % [NAMES[kind],DECISIONS[action]]
		status_line.add_theme_color_override("font_color",Color("94d1ab") if action == 1 else (Color("f1a19a") if action == 0 else Color("edc57c")))
		timing_line.text = "交互 %.1f ms · HTTP %.1f ms" % [float(row["end_us"]-row["start_us"])/1000.0,float(row["http_us"])/1000.0]
		cost_line.text = "观测成本 %.2f · 背包查询 %d" % [float(row["observation_cost"]),int(row["bag_queries"])]
		path_line.text = "观测帧 %d · 商店查询 %d · Prebag %d" % [row["frames"].size(),int(row["shop_queries"]),int(row["prebag_reads"])]
		result_label.text = "每次操作重置场景；拒识表示证据不足，不等同操作失败。"
		print("SF_SHOWCASE_CASE ",JSON.stringify(row))
	root.title = "暗影陨落 - 独立商店观测画面"
	dashboard.show()
	busy = false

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
	if not (await verify_geometry("startup")):
		fail("Showcase startup geometry mismatch")
		return
	print("SF_SHOWCASE_READY backend=",backend," native=true")
	if "--geometry-only" in args:
		dashboard.hide()
		if not (await verify_geometry("hidden")):
			fail("Showcase hidden geometry mismatch")
			return
		print("SF_SHOWCASE_GEOMETRY_ONLY: PASS backend=",backend)
		quit(0)
		return
	if not audit_mode:
		return
	for kind in ACTIONS:
		for layout in [0,2]:
			layout_select.select(layout)
			await manual_action(kind)
			if last_row.is_empty() or not last_row["actual"]:
				fail("Showcase audit transaction failed")
				return
			await process_frame
	print("SF_SHOWCASE_UI: PASS backend=",backend," sessions=8")
	quit(0)
