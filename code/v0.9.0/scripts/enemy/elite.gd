extends "res://scripts/enemy/enemy_base.gd"

const Zh = preload("res://scripts/ui/zh_cn.gd")
var attack_sequence := 0
var heavy := false

func _ready() -> void:
	max_hp = 90
	hp = max_hp
	move_speed = 32.0
	attack_distance = 27.0
	impact_distance = 30.0
	windup_time = 0.48
	cooldown_time = 1.15
	attack_damage = 16
	xp_reward = 36
	aggro_distance = 145.0
	super._ready()

func try_begin_attack() -> bool:
	# Alternate standard/heavy attacks; an interrupted warning still consumes
	# its sequence position, so repeated interruption cannot force heavy loops.
	if state == State.DEAD or hurt_timer > 0.0 or warning_timer > 0.0 or attack_timer > 0.0:
		return false
	var next_heavy := attack_sequence % 2 == 1
	if not super.try_begin_attack():
		return false
	heavy = next_heavy
	attack_sequence += 1
	impact_distance = 46.0 if heavy else 30.0
	windup_time = 0.72 if heavy else 0.48
	warning_timer = windup_time
	attack_damage = 24 if heavy else 16
	cooldown_time = 1.55 if heavy else 1.15
	return true

func _draw() -> void:
	draw_warning()
	if heavy and warning_timer > 0.0:
		draw_arc(Vector2.ZERO, impact_distance - 4.0, 0.0, TAU, 40, Color("d28ae8"), 2.0)
	if polished:
		Art.enemy_body(self, "elite", phase, velocity.length_squared() > 25.0, warning_timer > 0.0, hurt_timer > 0.0)
	else:
		var plate := Color("e7c4f5") if hurt_timer > 0.0 else Color("75618d")
		draw_rect(Rect2(-10, 7, 20, 5), Color("172521"))
		draw_rect(Rect2(-8, -4, 16, 15), plate)
		draw_rect(Rect2(-6, -13, 12, 10), Color("343344"))
		draw_rect(Rect2(-6, -13, 12, 3), Color("ad88ce"))
		draw_rect(Rect2(-4, -8, 3, 2), Color("f0b0ff"))
		draw_rect(Rect2(1, -8, 3, 2), Color("f0b0ff"))
		draw_line(Vector2(9, 6), Vector2(15, -10), Color("c8a2eb"), 4.0)
	draw_hp()
	draw_string(Zh.FONT, Vector2(-25, -20), "暗影守卫", HORIZONTAL_ALIGNMENT_CENTER, 50, 10, Color("e6b3ff"))
