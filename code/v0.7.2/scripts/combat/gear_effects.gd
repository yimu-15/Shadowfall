extends RefCounted

const Catalog = preload("res://scripts/inventory/item_catalog.gd")

static func tint(id: String, fallback: Color) -> Color:
	return Catalog.color(id) if Catalog.valid(id) else fallback

static func apply_hit(target, weapon_id: String, origin: Vector2) -> void:
	if target.hp <= 0:
		return
	if weapon_id in ["moonsteel_blade", "sunforged_blade", "iron_greatsword", "dusk_twins"]:
		target.slow_timer = maxf(target.slow_timer, 1.5)
	if weapon_id in ["shadowfang", "sunforged_blade", "ember_staff", "dusk_twins"]:
		target.knockback = (target.global_position - origin).normalized() * 125.0
