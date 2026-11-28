extends Node2D
# Separate presentation / encounter data; no new gameplay RNG.
const Zh = preload("res://scripts/ui/zh_cn.gd")
const SIZE := Vector2(960, 544)
const WALKABLE := Rect2(16, 50, 928, 470)
const GRID := Rect2i(0, 0, 120, 68)
const OBSTACLES: Array[Rect2] = [Rect2(148,74,24,48), Rect2(305,182,30,34), Rect2(88,146,24,28), Rect2(425,90,36,120), Rect2(480,300,40,100), Rect2(780,72,42,46), Rect2(775,320,36,100), Rect2(120,330,32,96), Rect2(320,430,74,24), Rect2(590,240,84,30)]
const CENTERS: Array[Vector2] = [Vector2(245,150), Vector2(700,150), Vector2(245,365), Vector2(690,410)]
const NAMES: Array[String] = ["林间营地", "枯木营地", "石径营地", "暗影遗迹"]
const REWARDS: Array[String] = ["health_potion", "moonsteel_blade", "warden_armor", "shadowfang"]
const GOLD: Array[int] = [12, 24, 24, 45]
const SPAWN_OFFSETS: Array[Vector2] = [Vector2(-35,-25),Vector2(35,-25),Vector2(-35,25),Vector2(35,25),Vector2(-60,0),Vector2(60,0),Vector2(0,-60),Vector2(0,60)]
const ACTIVATE := 150.0
const REARM := 180.0
const RESPAWN := 18.0
const COLS := 15
const ROWS := 8
var camps: Array[Dictionary] = []
var visited: Dictionary = {}
var completed := 0
var show_map := true

func _init() -> void:
	for i in range(CENTERS.size()):
		camps.append({"discovered": false, "remaining": 0, "clears": 0, "timer": 0.0, "phase": "dormant", "opened": false})

func cell_at(at: Vector2) -> Vector2i:
	return Vector2i(clampi(floori(at.x / 64.0), 0, COLS - 1), clampi(floori(at.y / 68.0), 0, ROWS - 1))

func discover(at: Vector2) -> void:
	if WALKABLE.has_point(at):
		visited[cell_at(at)] = true

func percent() -> int:
	return floori(100.0 * visited.size() / (COLS * ROWS))

func chest_at(i: int) -> Vector2:
	return CENTERS[i] + Vector2(0, 9)

func nearby_chest(at: Vector2, nav) -> int:
	for i in range(camps.size()):
		if camps[i]["discovered"] and at.distance_squared_to(chest_at(i)) <= 30.0 * 30.0 and nav.line_clear(at, chest_at(i)):
			return i
	return -1

func snapshot() -> Dictionary:
	return {"visited_cells": visited.size(), "camp_clears": completed, "camps": camps.duplicate(true)}

func _draw() -> void:
	for i in range(camps.size()):
		var c: Vector2 = CENTERS[i]
		# Mark camps with ground ring, chest icon and name, not a physical obstacle.
		draw_arc(c, 55.0, 0.0, TAU, 40, Color(0.62, 0.53, 0.36, 0.35), 1.0)
		draw_string(Zh.FONT, c + Vector2(-45, -62), NAMES[i], HORIZONTAL_ALIGNMENT_CENTER, 90, 11, Color("d9cba1"))
		var at := chest_at(i)
		var tint := Color("526253") if camps[i]["opened"] else (Color("e7bb58") if int(camps[i]["clears"]) > 0 else Color("80735a"))
		draw_rect(Rect2(at - Vector2(9, 6), Vector2(18, 12)), Color("26292d"))
		draw_rect(Rect2(at - Vector2(8, 5), Vector2(16, 10)), tint)
		draw_line(at - Vector2(8, 0), at + Vector2(8, 0), Color("26292d"), 2.0)
		draw_rect(Rect2(at - Vector2(2, 2), Vector2(4, 4)), Color("d8ca99"))
