extends SceneTree
# Font-only reference rendering. No game instance, fixture, label or private data.
const OUT := "res://data/research/gold_atlas_v056_hotfix01"
const SIZE := Vector2i(960,540)
class Atlas:
	extends Node2D
	const Zh = preload("res://scripts/ui/zh_cn.gd")
	var prefix: String = ""
	var check_mode: bool = false
	var single_mode: bool = false
	const MIXED: Array[String] = ["1234","9876","9081","2468","1357","5602","1023","8765","4321","7098"]
	func _draw() -> void:
		draw_rect(Rect2(0,0,480,270),Color("1d2935"))
		for i in range(11):
			var digits: String = ""
			if i < 10:
				digits = MIXED[i] if check_mode else (str(i) if single_mode else str(i).repeat(4))
			var value: String = prefix + digits
			var at := Vector2(62,15+22*i)
			var fitted: int = Zh.fit_size(value,12,350)
			draw_string_outline(Zh.FONT,at,value,HORIZONTAL_ALIGNMENT_LEFT,350,fitted,1,Color("111923"))
			draw_string(Zh.FONT,at,value,HORIZONTAL_ALIGNMENT_LEFT,350,fitted,Color("e7bb58"))
func _initialize() -> void:
	call_deferred("_run")
func fail(message: String) -> void:
	printerr("SF_GOLD_ATLAS_FAIL: ",message)
	quit(1)
func _run() -> void:
	if DisplayServer.get_name() == "headless":
		fail("real rendering required")
		return
	var path: String = ProjectSettings.globalize_path(OUT)
	if DirAccess.dir_exists_absolute(path) or DirAccess.make_dir_recursive_absolute(path) != OK:
		fail("output exists or cannot create; preserve existing atlas")
		return
	root.mode = Window.MODE_WINDOWED
	root.size = SIZE
	var canvas := Atlas.new()
	root.add_child(canvas)
	for page in ["shop","bag","shop_check","bag_check","shop_single","bag_single"]:
		canvas.prefix = "灰烬镇商店 | 金币 " if str(page).begins_with("shop") else "背包  |  金币 "
		canvas.check_mode = str(page).ends_with("_check")
		canvas.single_mode = str(page).ends_with("_single")
		canvas.queue_redraw()
		await process_frame
		await RenderingServer.frame_post_draw
		var img: Image = root.get_texture().get_image()
		if img == null or img.is_empty() or img.get_size() != SIZE:
			fail("atlas size")
			return
		img.convert(Image.FORMAT_RGB8)
		if img.save_png(path.path_join(str(page)+".png")) != OK:
			fail("save PNG")
			return
	var marker := FileAccess.open(path.path_join("COMPLETE"),FileAccess.WRITE)
	if marker == null:
		fail("marker")
		return
	marker.store_line("sf-gold-atlas-2")
	marker.close()
	print("SF_GOLD_ATLAS: PASS panels=2 digits=10 check_pages=2 single_pages=2 path=",path)
	quit(0)
