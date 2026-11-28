extends Node2D
# Research-only presentation overlay. Never called from the production scene.
const Zh = preload("res://scripts/ui/zh_cn.gd")
const MODES: Array[String] = ["clean", "receipt_missing", "false_success", "false_failure", "stale_balance", "stale_occupancy", "panel_occlusion", "dim_display", "stale_frame"]
var mode: String = "clean"
var prior_gold: int = 0
var prior_occupied: int = 0
var prior_frame: ImageTexture

func configure(id: String, gold: int, occupied: int, frame: Image = null) -> bool:
	if not MODES.has(id) or gold < 0 or occupied < 0 or occupied > 12:
		return false
	if id == "stale_frame" and (frame == null or frame.is_empty() or frame.get_size() != Vector2i(960,540)):
		return false
	mode = id
	prior_gold = gold
	prior_occupied = occupied
	prior_frame = null
	if id == "stale_frame":
		prior_frame = ImageTexture.create_from_image(frame)
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	queue_redraw()
	return true

func _field(rect: Rect2, message: String, size_px: int, tint: Color) -> void:
	draw_rect(rect, Color("192530"))
	if not message.is_empty():
		draw_string(Zh.FONT, rect.position + Vector2(3,rect.size.y-3), message, HORIZONTAL_ALIGNMENT_LEFT, rect.size.x-6, size_px, tint)

func _draw() -> void:
	match mode:
		"receipt_missing":
			_field(Rect2(59,228,355,14), "", 10, Color.WHITE)
		"false_success":
			_field(Rect2(59,228,355,14), "交易成功：生命药水已到账", 10, Color("9de5a4"))
		"false_failure":
			_field(Rect2(59,228,355,14), "交易失败：未获得物品", 10, Color("ff9292"))
		"stale_balance":
			_field(Rect2(59,49,355,15), "灰烬镇商店 | 金币 %d" % prior_gold, 12, Color("e7bb58"))
		"stale_occupancy":
			_field(Rect2(277,153,140,15), "背包 %d/12" % prior_occupied, 10, Color("e0dfce"))
		"panel_occlusion":
			draw_rect(Rect2(51,48,378,197), Color("28333b"))
		"dim_display":
			draw_rect(Rect2(0,0,480,270), Color(0.0,0.0,0.0,0.72))
		"stale_frame":
			if prior_frame != null:
				draw_texture_rect(prior_frame, Rect2(0,0,480,270), false)
