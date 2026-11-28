extends "res://scripts/enemy/enemy_base.gd"

func _ready() -> void:
	max_hp = 24
	hp = max_hp
	move_speed = 34.0
	attack_distance = 116.0
	windup_time = 0.50
	cooldown_time = 1.45
	attack_damage = 10
	xp_reward = 16
	aggro_distance = 155.0
	ranged = true
	super._ready()

func _draw() -> void:
	draw_warning()
	if polished:
		Art.enemy_body(self, "archer", phase, velocity.length_squared() > 25.0, warning_timer > 0.0, hurt_timer > 0.0)
	else:
		var cloak := Color("ead2f3") if hurt_timer > 0.0 else Color("65537e")
		draw_rect(Rect2(-10, 7, 20, 4), Color("20302a"))
		draw_colored_polygon(PackedVector2Array([Vector2(-9, 9), Vector2(-5, -7), Vector2(0, -13), Vector2(5, -7), Vector2(9, 9)]), cloak)
		draw_rect(Rect2(-4, -7, 8, 4), Color("252338"))
		draw_rect(Rect2(-3, -6, 2, 1), Color("e3b1f0"))
		draw_rect(Rect2(1, -6, 2, 1), Color("e3b1f0"))
		draw_arc(Vector2(5, 0), 8.0, -PI / 2.0, PI / 2.0, 10, Color("caa2dc"), 2.0)
		draw_line(Vector2(5, -8), Vector2(5, 8), Color("ddd3e3"), 1.0)
	draw_hp()
