extends StaticBody2D

var polished := false
var dimensions := Vector2.ZERO
var style := 0

func configure(rect: Rect2, kind: int) -> void:
	position = rect.get_center()
	dimensions = rect.size
	style = kind
	collision_layer = 1
	collision_mask = 0
	var shape := RectangleShape2D.new()
	shape.size = dimensions
	var collision := CollisionShape2D.new()
	collision.shape = shape
	add_child(collision)

func _draw() -> void:
	var r := Rect2(-dimensions * 0.5, dimensions)
	if polished:
		_draw_polished(r)
		return
	draw_rect(r, Color("162720"))
	if style == 0:
		# Tree thicket: the full visible rectangle is solid.
		draw_rect(r.grow(-2), Color("354d31"))
		for y in range(4, int(dimensions.y) - 2, 10):
			var p := r.position + Vector2(dimensions.x * 0.5, y + 3)
			draw_rect(Rect2(p - Vector2(8, 5), Vector2(16, 10)), Color("45623b"))
			draw_rect(Rect2(p - Vector2(5, 4), Vector2(10, 4)), Color("57774b"))
	elif style == 3:
		draw_rect(r.grow(-1), Color("8d557e"))
		for y in range(5, int(dimensions.y)-2, 8):
			draw_line(r.position+Vector2(1,y),r.position+Vector2(dimensions.x-1,y),Color("d9a1d0"),2.0)
	else:
		draw_rect(r.grow(-2), Color("53605c") if style == 1 else Color("605747"))
		for y in range(5, int(dimensions.y) - 2, 8):
			draw_line(r.position + Vector2(3, y), r.position + Vector2(dimensions.x - 3, y), Color("343f3c"), 1.0)
		draw_rect(Rect2(r.position + Vector2(3, 3), Vector2(dimensions.x - 6, 3)), Color("829087"))
	draw_rect(r, Color("718069"), false, 1.0)


func _draw_polished(r: Rect2) -> void:
	# The visible footprint still matches the actual solid rectangle.
	draw_rect(r, Color("17231e"))
	if style == 0:
		draw_rect(r.grow(-1.0), Color("30472e"))
		for y in range(7, int(dimensions.y) - 2, 13):
			var center := r.position + Vector2(dimensions.x*0.5,y)
			var width := minf(dimensions.x*0.43, 15.0)
			draw_rect(Rect2(center+Vector2(-2,1),Vector2(4,6)),Color("68523a"))
			draw_colored_polygon(PackedVector2Array([center+Vector2(0,-7),center+Vector2(-width,2),center+Vector2(-width*0.6,6),center+Vector2(width*0.6,6),center+Vector2(width,2)]),Color("416238"))
			draw_colored_polygon(PackedVector2Array([center+Vector2(0,-7),center+Vector2(-width,2),center+Vector2(0,4)]),Color("58764a"))
	elif style == 3:
		draw_rect(r.grow(-1.0),Color("523e60"))
		for y in range(5,int(dimensions.y)-2,8):
			draw_line(r.position+Vector2(1,y),r.position+Vector2(dimensions.x-1,y),Color("cda0df"),2.0)
		draw_rect(r.grow(-2),Color("e2b6e9"),false,1.0)
	else:
		var stone := Color("666e69") if style == 1 else Color("6d6254")
		draw_rect(r.grow(-1),stone.darkened(0.3))
		draw_rect(r.grow(-3),stone)
		for y in range(5,int(dimensions.y)-2,9):
			var split := dimensions.x * (0.35 if y % 2 == 0 else 0.65)
			draw_line(r.position+Vector2(2,y),r.position+Vector2(dimensions.x-2,y),stone.darkened(0.45),1.0)
			draw_line(r.position+Vector2(split,y-5),r.position+Vector2(split,y),stone.darkened(0.45),1.0)
			draw_line(r.position+Vector2(3,y+1),r.position+Vector2(dimensions.x-4,y+1),stone.lightened(0.15),1.0)
	draw_rect(r,Color("839077"),false,1.0)
