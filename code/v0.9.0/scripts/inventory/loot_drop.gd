extends Node2D

const Catalog = preload("res://scripts/inventory/item_catalog.gd")
var item_id := ""
var gold := 0
var claimed := false
var drop_id := 0
var highlighted := false
var auto_blocked := false

func configure(id: int, item: String, amount: int) -> void:
	drop_id = id
	item_id = item
	gold = amount

func _ready() -> void:
	add_to_group(&"loot_drops")
	queue_redraw()

func claim(inventory) -> bool:
	if claimed or not inventory.accept_loot(item_id, gold):
		return false
	claimed = true
	hide()
	queue_free()
	return true

func _draw() -> void:
	var tint := Color("e7bb58") if item_id.is_empty() else Catalog.color(item_id)
	draw_circle(Vector2.ZERO, 9.0, Color(tint, 0.12))
	draw_rect(Rect2(-5, -3, 10, 6), Color("19242b"))
	draw_rect(Rect2(-4, -4, 8, 8), tint)
	match Catalog.kind(item_id):
		"weapon": draw_line(Vector2(-3, 3), Vector2(3, -3), Color("202832"), 2.0)
		"armor": draw_rect(Rect2(-2, -2, 4, 4), Color("202832"))
		"potion": draw_circle(Vector2(0, 1), 2.5, Color("d95b70"))
		_: draw_circle(Vector2.ZERO, 2.0, Color("9d6c2c"))
	if Catalog.info(item_id).get("quality", "") == "legendary":
		draw_arc(Vector2.ZERO, 10.0, 0.0, TAU, 24, tint, 1.5)
		for i in range(4):
			var ray := Vector2.from_angle(i * PI / 2.0)
			draw_line(ray * 10.0, ray * 14.0, tint, 1.0)
	if highlighted:
		draw_arc(Vector2.ZERO, 12.0, 0.0, TAU, 24, tint, 1.0)
