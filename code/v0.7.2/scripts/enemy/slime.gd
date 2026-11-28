extends "res://scripts/enemy/enemy_base.gd"

func _draw() -> void:
	draw_warning()
	if polished:
		Art.enemy_body(self, "slime", phase, velocity.length_squared() > 25.0, warning_timer > 0.0, hurt_timer > 0.0)
	else:
		var bob := floorf(sin(phase) * 2.0)
		var body_color := Color("d0f1cf") if hurt_timer > 0.0 else Color("699b77")
		draw_rect(Rect2(-10, 5, 20, 5), Color(0.02, 0.04, 0.05, 0.6))
		draw_rect(Rect2(-9, -4 + bob, 18, 12 - bob), Color("253f39"))
		draw_rect(Rect2(-6, -8 + bob, 12, 15 - bob), body_color)
		draw_rect(Rect2(-8, -3 + bob, 16, 8 - bob), body_color)
		draw_rect(Rect2(-5, -3 + bob, 3, 3), Color("172b29"))
		draw_rect(Rect2(2, -3 + bob, 3, 3), Color("172b29"))
	draw_hp()
