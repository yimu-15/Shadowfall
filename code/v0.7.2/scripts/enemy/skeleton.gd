extends "res://scripts/enemy/enemy_base.gd"

func _ready() -> void:
	max_hp = 48
	hp = max_hp
	move_speed = 36.0
	attack_distance = 23.0
	impact_distance = 29.0
	windup_time = 0.44
	cooldown_time = 1.10
	attack_damage = 14
	xp_reward = 20
	aggro_distance = 120.0
	super._ready()

func _draw() -> void:
	draw_warning()
	if polished:
		Art.enemy_body(self, "skeleton", phase, velocity.length_squared() > 25.0, warning_timer > 0.0, hurt_timer > 0.0)
	else:
		var bone := Color("fff5d7") if hurt_timer > 0.0 else Color("d2cbbb")
		draw_rect(Rect2(-10, 7, 20, 4), Color("20302a"))
		draw_rect(Rect2(-5, -13, 10, 9), bone)
		draw_rect(Rect2(-3, -10, 2, 2), Color("303b3b"))
		draw_rect(Rect2(2, -10, 2, 2), Color("303b3b"))
		draw_line(Vector2(0, -4), Vector2(0, 6), bone, 3.0)
		draw_line(Vector2(-5, 0), Vector2(5, 0), bone, 2.0)
		draw_line(Vector2(-4, 6), Vector2(-6, 11), bone, 3.0)
		draw_line(Vector2(4, 6), Vector2(6, 11), bone, 3.0)
		draw_line(Vector2(7, 3), Vector2(13, -10), Color("dfe1e0"), 3.0)
	draw_hp()
