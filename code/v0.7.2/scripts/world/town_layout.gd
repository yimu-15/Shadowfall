extends Node2D

const Zh = preload("res://scripts/ui/zh_cn.gd")
# Only the roofs/buildings are solid; NPCs and rest point are walkable markers.
const BUILDINGS: Array[Rect2] = [Rect2(60, 60, 90, 28), Rect2(330, 60, 90, 28), Rect2(202, 60, 76, 28)]
var polished := false
var town := false
var show_elder := false
var bodies: Array[StaticBody2D] = []

func _ready() -> void:
	for rect in BUILDINGS:
		var body := StaticBody2D.new()
		body.position = rect.get_center()
		body.collision_layer = 0
		body.collision_mask = 0
		var shape := RectangleShape2D.new()
		shape.size = rect.size
		var collision := CollisionShape2D.new()
		collision.shape = shape
		body.add_child(collision)
		add_child(body)
		bodies.append(body)

func set_town(value: bool) -> void:
	town = value
	for body in bodies:
		body.collision_layer = 1 if town else 0
	queue_redraw()

func _caption(at: Vector2, value: String, tint: Color = Color("e7d7ad")) -> void:
	var width := Zh.FONT.get_string_size(value, HORIZONTAL_ALIGNMENT_LEFT, -1, 10).x
	draw_string(Zh.FONT, at - Vector2(width * 0.5, 0), value, HORIZONTAL_ALIGNMENT_LEFT, -1, 10, tint)

func _gate(at: Vector2, title: String) -> void:
	draw_circle(at, 13.0, Color("274449"))
	draw_arc(at, 13.0, 0.0, TAU, 32, Color("8fc8cc"), 2.0)
	draw_line(at - Vector2(5, 0), at + Vector2(5, 0), Color("d1efec"), 2.0)
	draw_line(at + Vector2(5, 0), at + Vector2(1, -4), Color("d1efec"), 2.0)
	draw_line(at + Vector2(5, 0), at + Vector2(1, 4), Color("d1efec"), 2.0)
	_caption(at + Vector2(0, -17), title)

func _npc(at: Vector2, title: String, tint: Color) -> void:
	draw_circle(at, 10.0, Color(tint, 0.15))
	draw_rect(Rect2(at + Vector2(-6, -5), Vector2(12, 15)), tint)
	draw_rect(Rect2(at + Vector2(-4, -13), Vector2(8, 8)), Color("d6b99c"))
	draw_rect(Rect2(at + Vector2(-5, -15), Vector2(10, 3)), Color("594c48"))
	if polished:
		draw_line(at+Vector2(-5,-4),at+Vector2(0,3),tint.lightened(0.35),1.5)
		draw_line(at+Vector2(5,-4),at+Vector2(0,3),tint.lightened(0.35),1.5)
		draw_rect(Rect2(at+Vector2(-5,4),Vector2(10,2)),Color("544435"))
		draw_rect(Rect2(at+Vector2(-1,4),Vector2(2,2)),Color("e7bb58"))
	_caption(at + Vector2(0, 23), title, tint.lightened(0.3))

func _draw() -> void:
	if not town:
		_gate(Vector2(36, 149), "回镇")
		return
	draw_rect(Rect2(0, 44, 480, 206), Color("3b3930"))
	for y in range(52, 246, 12):
		for x in range(16, 464, 16):
			var shade := Color("454338") if (floori(x / 16.0) + floori(y / 12.0)) % 2 == 0 else Color("414033")
			draw_rect(Rect2(x + (6 if y % 24 == 4 else 0), y, 14, 10), shade)
	draw_rect(Rect2(24, 137, 432, 25), Color("605646"))
	draw_rect(Rect2(227, 88, 26, 142), Color("605646"))
	for rect in BUILDINGS:
		draw_rect(rect, Color("251f24"))
		draw_rect(rect.grow(-2), Color("765447"))
		if polished:
			draw_rect(Rect2(rect.position+Vector2(3,3),Vector2(rect.size.x-6,9)),Color("9b6b50"))
			draw_line(rect.position+Vector2(2,2),rect.position+Vector2(rect.size.x-2,2),Color("c69874"),2.0)
			for x in range(8,int(rect.size.x)-3,12):
				draw_line(rect.position+Vector2(x,5),rect.position+Vector2(x-3,rect.size.y-3),Color("4d3a32"),1.0)
		for y in range(4, int(rect.size.y), 6):
			draw_line(rect.position + Vector2(2, y), rect.position + Vector2(rect.size.x - 2, y), Color("a0755c"), 1.0)
	_npc(Vector2(105, 107), "装备商人", Color("c4a373"))
	_npc(Vector2(375, 107), "技能导师", Color("a78bc4"))
	_caption(Vector2(240, 83), "灰烬镇")
	if show_elder:
		_npc(Vector2(240, 108), "村庄长老", Color("b7bf88"))
	draw_circle(Vector2(240, 205), 13.0, Color("426656"))
	draw_arc(Vector2(240, 205), 13.0, 0.0, TAU, 32, Color("a5d6aa"), 2.0)
	draw_line(Vector2(235, 205), Vector2(245, 205), Color("d0efd0"), 2.0)
	draw_line(Vector2(240, 200), Vector2(240, 210), Color("d0efd0"), 2.0)
	_caption(Vector2(240, 227), "恢复点")
	_gate(Vector2(432, 149), "前往森林")
