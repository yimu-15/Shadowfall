extends Node2D

const Effects = preload("res://scripts/combat/gear_effects.gd")
var weapon_id := ""
var sword_wave := false
var direction := Vector2.RIGHT
var speed := 155.0
var damage := 10
var lifetime := 2.0
var friendly := false
var spent := false

func configure(origin: Vector2, aim: Vector2, rate: float, power: int, duration: float, from_player: bool) -> void:
	position = origin
	direction = aim.normalized() if not aim.is_zero_approx() else Vector2.RIGHT
	speed = rate
	damage = power
	lifetime = duration
	friendly = from_player

func _ready() -> void:
	# Caller supplies world coordinates; Actors is currently at identity transform.
	add_to_group(&"projectiles")
	z_index = 2

func _physics_process(delta: float) -> void:
	if spent or delta <= 0.0:
		return
	var elapsed := minf(delta, lifetime)
	var end := global_position + direction * speed * elapsed
	var mask := 5 if friendly else 3
	var query := PhysicsRayQueryParameters2D.create(global_position, end, mask)
	query.hit_from_inside = true
	var hit := get_world_2d().direct_space_state.intersect_ray(query)
	if not hit.is_empty():
		global_position = hit["position"]
		resolve_collision(hit["collider"])
		return
	global_position = end
	lifetime -= elapsed
	if lifetime <= 0.00001:
		spent = true
		queue_free()
	queue_redraw()

# Single consumption even if target is immune; walls have no receive_hit method.
func resolve_collision(body: Object) -> bool:
	if spent:
		return false
	spent = true
	var applied := false
	if is_instance_valid(body) and not body.is_queued_for_deletion() and body.has_method("receive_hit"):
		if friendly:
			body.hit_weapon = weapon_id
			applied = body.receive_hit(damage, global_position, false)
			if applied and body.hp > 0:
				Effects.apply_hit(body, weapon_id, global_position - direction * 8.0)
		else:
			applied = body.receive_hit(damage, global_position)
	queue_free()
	return applied

func _draw() -> void:
	var tint := Effects.tint(weapon_id, Color("9fe4ff")) if friendly else Color("dfa0ef")
	draw_line(-direction * 8.0, Vector2.ZERO, tint, 2.0)
	draw_circle(Vector2.ZERO, 2.5, tint)
	if sword_wave:
		draw_arc(Vector2.ZERO, 7.0, direction.angle() - 1.2, direction.angle() + 1.2, 12, tint, 3.0)

	if friendly and weapon_id == "sunforged_blade":
		draw_arc(Vector2.ZERO, 5.0, 0.0, TAU, 16, tint, 1.5)
	elif friendly and weapon_id == "shadowfang":
		draw_line(-direction * 13.0, Vector2.ZERO, tint, 1.0)
	elif friendly and weapon_id == "moonsteel_blade":
		draw_line(direction.orthogonal() * -4.0, direction.orthogonal() * 4.0, tint, 1.0)
