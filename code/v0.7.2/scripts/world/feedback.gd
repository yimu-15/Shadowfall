extends Node2D

const Zh = preload("res://scripts/ui/zh_cn.gd")

var polished := false
var labels: Array[Dictionary] = []
var gear_hits: Array[Dictionary] = []
var bursts: Array[Dictionary] = []
var camera: Camera2D
var shake_enabled := true
var shake_timer := 0.0
var shake_strength := 0.0
const SHAKE_DURATION := 0.12

func shake(strength: float) -> void:
	if not shake_enabled:
		return
	shake_strength = maxf(shake_strength, strength)
	shake_timer = SHAKE_DURATION


func pop(at: Vector2, value: String, color: Color) -> void:
	labels.append({"pos": at, "text": value, "color": color, "life": 0.75})

func burst(at: Vector2) -> void:
	bursts.append({"pos": at, "life": 0.35})

func gear_hit(at: Vector2, tint: Color, quality: String) -> void:
	gear_hits.append({"pos": at, "tint": tint, "quality": quality, "life": 0.24})

func _process(delta: float) -> void:
	for i in range(gear_hits.size() - 1, -1, -1):
		gear_hits[i]["life"] -= delta
		if gear_hits[i]["life"] <= 0.0:
			gear_hits.remove_at(i)
	shake_timer = maxf(0.0, shake_timer - delta)
	if is_instance_valid(camera):
		if shake_timer > 0.0 and shake_enabled:
			# Cosmetic only; never consumes gameplay RNG or moves actors.
			var elapsed := SHAKE_DURATION - shake_timer
			var amplitude := shake_strength * shake_timer / SHAKE_DURATION
			camera.offset = Vector2(roundf(sin(elapsed * 115.0) * amplitude), roundf(cos(elapsed * 91.0) * amplitude))
		else:
			camera.offset = Vector2.ZERO
			shake_strength = 0.0
	for i in range(labels.size() - 1, -1, -1):
		labels[i]["life"] -= delta
		if labels[i]["life"] <= 0.0:
			labels.remove_at(i)
	for i in range(bursts.size() - 1, -1, -1):
		bursts[i]["life"] -= delta
		if bursts[i]["life"] <= 0.0:
			bursts.remove_at(i)
	queue_redraw()

func _draw() -> void:
	for entry in gear_hits:
		var life: float = entry["life"]
		var pos: Vector2 = entry["pos"]
		var tint: Color = entry["tint"]
		tint.a = life / 0.24
		var radius := 5.0 + (0.24 - life) * 60.0
		var count := 4 if entry["quality"] == "common" else 8
		for i in range(count):
			var ray := Vector2.from_angle(i * TAU / count)
			draw_line(pos + ray * radius, pos + ray * (radius + 4.0), tint, 2.0)
		if entry["quality"] == "epic" or entry["quality"] == "legendary":
			draw_arc(pos, radius, 0.0, TAU, 24, tint, 2.0)
	for entry in labels:
		var life: float = entry["life"]
		var pos: Vector2 = entry["pos"] + Vector2(0, -12 - (0.75 - life) * 24.0)
		var color: Color = entry["color"]
		color.a = minf(1.0, life * 4.0)
		var text: String = entry["text"]
		pos.x -= Zh.FONT.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, 12).x * 0.5
		if polished:
			draw_string_outline(Zh.FONT, pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, 12, 2, Color(0.04,0.06,0.08,color.a))
		draw_string(Zh.FONT, pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, 12, color)
	for entry in bursts:
		var life: float = entry["life"]
		var pos: Vector2 = entry["pos"]
		var radius := 8.0 + (0.35 - life) * 50.0
		if polished:
			draw_arc(pos, radius, 0.0, TAU, 32, Color(0.87,0.82,0.55,life / 0.35), 1.5, true)
			for j in range(10):
				var d := Vector2.from_angle(j * TAU / 10.0 + life)
				draw_line(pos+d*radius*0.6,pos+d*radius,Color(0.89,0.83,0.6,life/0.35),1.5,true)
		for i in range(8):
			var offset := Vector2.from_angle(i * TAU / 8.0) * radius
			draw_rect(Rect2(pos + offset, Vector2(3, 3)), Color(0.75, 0.9, 0.60, life / 0.35))
