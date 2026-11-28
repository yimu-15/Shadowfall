extends Node2D

const Zh = preload("res://scripts/ui/zh_cn.gd")
const SIZE := Vector2(960, 544)
const WALKABLE := Rect2(16, 50, 928, 470)
const GRID := Rect2i(0, 0, 120, 68)
const FOREST_ENTRY := Vector2(920, 270)
const EXIT := Vector2(36, 270)
const BOSS_GATE := Vector2(920, 270)
const CENTERS: Array[Vector2] = [Vector2(160,270), Vector2(480,270), Vector2(800,270)]
const NAMES: Array[String] = ["沉寂前厅", "骸骨回廊", "封印圣殿"]
const RANKS: Array[int] = [4, 5, 6]
const ITEMS: Array[String] = ["warden_armor", "shadowfang", "sunforged_blade"]
const GOLD: Array[int] = [30, 50, 80]
const STATIC_RECTS: Array[Rect2] = [Rect2(312,50,16,166), Rect2(312,324,16,196), Rect2(632,50,16,166), Rect2(632,324,16,196), Rect2(110,115,32,44), Rect2(430,115,32,44), Rect2(750,115,32,44), Rect2(178,400,32,44), Rect2(498,400,32,44), Rect2(818,400,32,44)]
const GATES: Array[Rect2] = [Rect2(312,216,16,108), Rect2(632,216,16,108)]
const OFFSETS: Array[Vector2] = [Vector2(-68,-65),Vector2(68,-65),Vector2(-68,65),Vector2(68,65),Vector2(-100,0),Vector2(100,0),Vector2(0,-90),Vector2(0,90)]
var polished := false
var boss_status := ""
var rooms: Array[Dictionary] = []
var active := false
var forest_unlocked := false
var show_map := true
var discovered: Dictionary = {}

func _init() -> void:
	for i in range(CENTERS.size()):
		rooms.append({"phase":"dormant", "remaining":0, "opened":false})

func cleared_count() -> int:
	var count := 0
	for room in rooms:
		if room["phase"] == "cleared":
			count += 1
	return count

func room_unlocked(i: int) -> bool:
	return i >= 0 and i < rooms.size() and (i == 0 or rooms[i-1]["phase"] == "cleared")

func room_at(at: Vector2) -> int:
	return clampi(floori(at.x / 320.0), 0, 2)

func chest_at(i: int) -> Vector2:
	return CENTERS[i] + Vector2(0, 24)

func nearby_chest(at: Vector2, nav) -> int:
	for i in range(rooms.size()):
		if discovered.has(i) and at.distance_squared_to(chest_at(i)) <= 900.0 and nav.line_clear(at, chest_at(i)):
			return i
	return -1

func collision_rects() -> Array[Rect2]:
	var result: Array[Rect2] = STATIC_RECTS.duplicate()
	for i in range(GATES.size()):
		if rooms[i]["phase"] != "cleared":
			result.append(GATES[i])
	return result

func snapshot() -> Dictionary:
	return {"rooms":rooms.duplicate(true), "rooms_cleared":cleared_count(), "boss_gate_unlocked":cleared_count()==3, "discovered_rooms":discovered.size()}

func _marker(at: Vector2, label: String, tint: Color) -> void:
	draw_circle(at, 13.0, Color(tint, 0.20))
	draw_arc(at, 13.0, 0.0, TAU, 32, tint, 2.0)
	draw_string(Zh.FONT, at + Vector2(-45,-18), label, HORIZONTAL_ALIGNMENT_CENTER, 90, 10, tint)

func _draw() -> void:
	if not active:
		_marker(FOREST_ENTRY, "遗忘地牢" if forest_unlocked else "地牢封印", Color("b7a0d8") if forest_unlocked else Color("a18b72"))
		return
	draw_rect(Rect2(Vector2.ZERO,SIZE), Color("24252c"))
	for y in range(50,520,16):
		for x in range(16,944,24):
			var shade := Color("393941") if (floori(x/24.0)+floori(y/16.0))%2==0 else Color("32323a")
			draw_rect(Rect2(x,y,22,14), shade)
			if polished:
				draw_line(Vector2(x+1,y+1),Vector2(x+21,y+1),shade.lightened(0.12),1.0)
				draw_line(Vector2(x+1,y+2),Vector2(x+1,y+12),shade.lightened(0.08),1.0)
				if (x+y) % 5 == 0:
					draw_line(Vector2(x+12,y+3),Vector2(x+9,y+8),shade.darkened(0.25),1.0)
	draw_rect(WALKABLE, Color("837a77"), false, 2.0)
	for i in range(rooms.size()):
		var c: Vector2 = CENTERS[i]
		var tint := Color("9ac7a2") if rooms[i]["phase"]=="cleared" else Color("bda3d5")
		draw_string(Zh.FONT,c+Vector2(-70,-112),NAMES[i],HORIZONTAL_ALIGNMENT_CENTER,140,13,tint)
		draw_arc(c,90.0,0.0,TAU,48,Color(tint,0.22),1.0)
		var at := chest_at(i)
		var chest_tint := Color("526253") if rooms[i]["opened"] else (Color("e7bb58") if rooms[i]["phase"]=="cleared" else Color("80735a"))
		draw_rect(Rect2(at-Vector2(10,7),Vector2(20,14)),Color("202129"))
		draw_rect(Rect2(at-Vector2(8,5),Vector2(16,10)),chest_tint)
		draw_line(at-Vector2(8,0),at+Vector2(8,0),Color("24252c"),2.0)
	for i in range(GATES.size()):
		if rooms[i]["phase"] != "cleared":
			draw_rect(GATES[i], Color("8d557e"))
			for y in range(220,324,12):
				draw_line(Vector2(GATES[i].position.x,y),Vector2(GATES[i].end.x,y),Color("d9a1d0"),2.0)
	_marker(EXIT,"返回森林",Color("83c3ff"))
	_marker(BOSS_GATE,boss_status if not boss_status.is_empty() else ("首领封印已解除" if cleared_count()==3 else "首领封印"),Color("e7bb58") if cleared_count()==3 else Color("ba8299"))
