extends RefCounted

const Effects = preload("res://scripts/combat/gear_effects.gd")
const Profile = preload("res://scripts/combat/weapon_profile.gd")
const REACH := 39.0
const HALF_ANGLE := 0.95

# Pure geometry: no HUD or research state is involved in damage decisions.
static func in_arc(origin: Vector2, aim: Vector2, target: Vector2, reach: float = REACH, half_angle: float = HALF_ANGLE) -> bool:
	var offset := target - origin
	if offset.length_squared() > reach * reach:
		return false
	if offset.length_squared() < 0.0001:
		return true
	if aim.length_squared() < 0.0001:
		return false
	return aim.normalized().dot(offset.normalized()) >= cos(half_angle)

static func strike(tree: SceneTree, origin: Vector2, aim: Vector2, damage: int, critical: bool = false, weapon_id: String = "") -> int:
	var hits := 0
	var candidates := tree.get_nodes_in_group(&"enemies")
	if Profile.single_target(weapon_id):
		candidates.sort_custom(func(a, b):
			var da: float = origin.distance_squared_to(a.global_position)
			var db: float = origin.distance_squared_to(b.global_position)
			return a.enemy_id < b.enemy_id if da == db else da < db)
	for candidate in candidates:
		var target = candidate
		if not is_instance_valid(target) or target.is_queued_for_deletion():
			continue
		if in_arc(origin, aim, target.global_position, Profile.reach(weapon_id), Profile.half_angle(weapon_id)) and target.has_clear_line(origin):
			target.hit_weapon = weapon_id
			if target.receive_hit(damage, origin, critical):
				Effects.apply_hit(target, weapon_id, origin)
				hits += 1
				if Profile.single_target(weapon_id):
					break
	return hits

static func radial_strike(tree: SceneTree, origin: Vector2, radius: float, damage: int, weapon_id: String = "", heal_stats = null) -> int:
	var hits := 0
	for target in tree.get_nodes_in_group(&"enemies"):
		if not is_instance_valid(target) or target.is_queued_for_deletion():
			continue
		if origin.distance_squared_to(target.global_position) <= radius * radius and target.has_clear_line(origin):
			target.hit_weapon = weapon_id
			var hp_before: int = target.hp
			if target.receive_hit(damage, origin, false):
				Effects.apply_hit(target, weapon_id, origin)
				if heal_stats != null:
					heal_stats.heal(floori(maxi(0, hp_before - target.hp) * 0.25))
				hits += 1
	return hits
