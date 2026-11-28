extends RefCounted
# Original vector art at the unchanged 480x270 logical scale.
# No physics, random state, event or gameplay mutations.

static func player_body(canvas: CanvasItem, cloak: Color, facing: Vector2, phase: float, moving: bool, hurt: bool, windup: bool) -> void:
	var bob := sin(phase) * (1.15 if moving else 0.4)
	var step := sin(phase) * (3.0 if moving else 0.0)
	var side := -1.0 if facing.x < 0.0 else 1.0
	var dark := Color("202032")
	var edge := cloak.lightened(0.38)
	var cloth := cloak.darkened(0.28)
	var lean := side * (-1.6 if windup else 0.0)
	var at := Vector2(lean, bob)
	canvas.draw_colored_polygon(PackedVector2Array([at+Vector2(-6,-5), at+Vector2(6,-5), at+Vector2(9,10), at+Vector2(-8,10)]), dark)
	canvas.draw_colored_polygon(PackedVector2Array([at+Vector2(-5,-5), at+Vector2(5,-5), at+Vector2(7,8), at+Vector2(-6,8)]), cloth)
	canvas.draw_line(Vector2(-3,5), Vector2(-4,10+step), dark, 4.0, true)
	canvas.draw_line(Vector2(3,5), Vector2(4,10-step), dark, 4.0, true)
	canvas.draw_line(Vector2(-5,10+step), Vector2(-2,10+step), Color("82929a"), 2.0)
	canvas.draw_line(Vector2(2,10-step), Vector2(5,10-step), Color("82929a"), 2.0)
	canvas.draw_colored_polygon(PackedVector2Array([at+Vector2(-5,-5),at+Vector2(5,-5),at+Vector2(5,2),at+Vector2(0,6),at+Vector2(-5,2)]), cloak)
	canvas.draw_line(at+Vector2(-4,-4),at+Vector2(0,0),edge,1.2,true)
	canvas.draw_line(at+Vector2(0,0),at+Vector2(4,-4),edge,1.2,true)
	for x in [-6.0,6.0]:
		canvas.draw_circle(at+Vector2(x,-3),3.4,dark)
		canvas.draw_circle(at+Vector2(x,-4),2.5,edge)
	canvas.draw_rect(Rect2(at+Vector2(-5,3),Vector2(10,2)),Color("48352d"))
	canvas.draw_rect(Rect2(at+Vector2(-1,3),Vector2(2,2)),Color("e5bd73"))
	canvas.draw_colored_polygon(PackedVector2Array([at+Vector2(-5,-5),at+Vector2(-5,-11),at+Vector2(-2,-14),at+Vector2(3,-14),at+Vector2(5,-11),at+Vector2(5,-5)]),Color("b6c4c4") if not hurt else Color("f4e3df"))
	canvas.draw_line(at+Vector2(-3,-12),at+Vector2(2,-12),Color("edf2e6"),1.0)
	canvas.draw_rect(Rect2(at+Vector2(-3,-10),Vector2(6,3)),dark)
	canvas.draw_rect(Rect2(at+Vector2(side*1.5-0.5,-9),Vector2(1,1)),Color("a9d7de"))

static func enemy_body(canvas: CanvasItem, kind: String, phase: float, moving: bool, warning: bool, hurt: bool) -> void:
	var bob := sin(phase) * (1.4 if moving else 0.45)
	var step := sin(phase) * (2.6 if moving else 0.0)
	var at := Vector2(0,bob)
	var ink := Color("1c242a")
	canvas.draw_rect(Rect2(-10,7,20,4),Color(0.02,0.04,0.05,0.5))
	match kind:
		"slime":
			var body := Color("8bc895") if not hurt else Color("e1f8d6")
			var p := PackedVector2Array([Vector2(-11,5),Vector2(-10,-1),Vector2(-6,-7+bob),Vector2(0,-9+bob),Vector2(6,-7+bob),Vector2(10,-1),Vector2(11,5),Vector2(6,8),Vector2(-6,8)])
			canvas.draw_colored_polygon(p,body.darkened(0.28))
			canvas.draw_colored_polygon(PackedVector2Array([Vector2(-8,3),Vector2(-7,-3),Vector2(-3,-6+bob),Vector2(4,-6+bob),Vector2(8,-1),Vector2(7,4)]),body)
			canvas.draw_line(Vector2(-4,-4+bob),Vector2(2,-5+bob),body.lightened(0.5),2.0,true)
			for x in [-4,3]:
				canvas.draw_rect(Rect2(x,-1+bob,2,3),ink)
			canvas.draw_line(Vector2(-1,4),Vector2(2,4),ink,1.0)
		"skeleton":
			var bone := Color("e3d5b8") if not hurt else Color("fff5df")
			canvas.draw_line(Vector2(-3,4),Vector2(-5,10+step),bone,2.5,true)
			canvas.draw_line(Vector2(3,4),Vector2(5,10-step),bone,2.5,true)
			canvas.draw_line(at+Vector2(0,-4),at+Vector2(0,6),bone,3.0)
			for y in [-2,0,2]:
				canvas.draw_line(at+Vector2(-4,y),at+Vector2(4,y),bone,1.5)
			canvas.draw_circle(at+Vector2(0,-9),5.6,ink)
			canvas.draw_circle(at+Vector2(0,-10),4.9,bone)
			canvas.draw_rect(Rect2(at+Vector2(-4,-11),Vector2(3,2)),ink)
			canvas.draw_rect(Rect2(at+Vector2(1,-11),Vector2(3,2)),ink)
			canvas.draw_rect(Rect2(at+Vector2(-2,-6),Vector2(4,2)),bone)
			var tip := Vector2(15,-13) if warning else Vector2(14,3)
			canvas.draw_line(at+Vector2(6,3),at+tip,Color("e1e6df"),3.0,true)
			canvas.draw_line(at+Vector2(4,1),at+Vector2(9,5),Color("947d59"),2.0)
		"archer":
			var cloth := Color("796298") if not hurt else Color("dfc3ef")
			canvas.draw_colored_polygon(PackedVector2Array([at+Vector2(-10,9),at+Vector2(-5,-7),at+Vector2(0,-14),at+Vector2(6,-7),at+Vector2(10,9)]),ink)
			canvas.draw_colored_polygon(PackedVector2Array([at+Vector2(-8,8),at+Vector2(-4,-6),at+Vector2(0,-12),at+Vector2(5,-6),at+Vector2(8,8)]),cloth)
			canvas.draw_line(at+Vector2(0,-11),at+Vector2(-5,6),cloth.lightened(0.25),1.5,true)
			canvas.draw_rect(Rect2(at+Vector2(-4,-8),Vector2(8,4)),ink)
			canvas.draw_line(at+Vector2(-3,-6),at+Vector2(3,-6),Color("edb4fd"),1.5)
			canvas.draw_arc(at+Vector2(7,0),8.0,-PI/2.0,PI/2.0,16,Color("d3ad7b"),2.0,true)
			canvas.draw_line(at+Vector2(7,-8),at+Vector2(4 if warning else 7,0),Color("dfd9c7"),1.0,true)
			canvas.draw_line(at+Vector2(4 if warning else 7,0),at+Vector2(7,8),Color("dfd9c7"),1.0,true)
		_:
			var plate := Color("9574be") if not hurt else Color("edcdf5")
			canvas.draw_line(Vector2(-4,4),Vector2(-5,11+step),ink,4.0)
			canvas.draw_line(Vector2(4,4),Vector2(5,11-step),ink,4.0)
			canvas.draw_rect(Rect2(at+Vector2(-8,-5),Vector2(16,15)),ink)
			canvas.draw_colored_polygon(PackedVector2Array([at+Vector2(-6,-5),at+Vector2(6,-5),at+Vector2(6,5),at+Vector2(0,9),at+Vector2(-6,5)]),plate)
			for x in [-8,8]:
				canvas.draw_circle(at+Vector2(x,-3),4.0,plate.darkened(0.25))
				canvas.draw_line(at+Vector2(x-2,-5),at+Vector2(x+2,-5),plate.lightened(0.5),1.0)
			canvas.draw_rect(Rect2(at+Vector2(-6,-14),Vector2(12,10)),ink)
			canvas.draw_line(at+Vector2(-5,-13),at+Vector2(5,-13),plate.lightened(0.4),2.0)
			canvas.draw_line(at+Vector2(-4,-8),at+Vector2(4,-8),Color("f7bbff"),2.0)
			canvas.draw_line(at+Vector2(-4,-3),at+Vector2(0,1),plate.lightened(0.5),1.5)
			canvas.draw_line(at+Vector2(0,1),at+Vector2(4,-3),plate.lightened(0.5),1.5)
			canvas.draw_line(at+Vector2(9,6),at+(Vector2(4,-21) if warning else Vector2(16,-10)),Color("dac2fa"),4.0,true)

static func skill_icon(canvas: CanvasItem, at: Vector2, slot: int, tint: Color) -> void:
	match slot:
		0:
			for i in range(3):
				var d := Vector2.from_angle(i*PI/3.0)*3.5
				canvas.draw_line(at-d,at+d,tint,1.0,true)
		1:
			canvas.draw_circle(at+Vector2(1,-1),2.6,tint)
			canvas.draw_line(at+Vector2(-4,3),at+Vector2(1,-1),tint,1.5,true)
		2:
			canvas.draw_colored_polygon(PackedVector2Array([at+Vector2(1,-4),at+Vector2(-3,1),at+Vector2(0,1),at+Vector2(-1,4),at+Vector2(4,-1),at+Vector2(1,-1)]),tint)
		3:
			canvas.draw_colored_polygon(PackedVector2Array([at+Vector2(-3,4),at+Vector2(-4,0),at+Vector2(-1,-4),at+Vector2(1,0),at+Vector2(3,-2),at+Vector2(4,2),at+Vector2(2,4)]),tint)
		4:
			canvas.draw_line(at+Vector2(-3,0),at+Vector2(3,0),tint,2.0)
			canvas.draw_line(at+Vector2(0,-3),at+Vector2(0,3),tint,2.0)
		_:
			canvas.draw_arc(at+Vector2(-2,0),5.0,-0.85,0.85,12,tint,2.0,true)
