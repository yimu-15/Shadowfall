extends CharacterBody2D

signal died(enemy, xp: int)
signal damaged(enemy, amount: int, critical: bool)

enum State { IDLE, CHASE, ATTACK, HURT, DEAD }
const SPEED := 42.0
const ATTACK_DISTANCE := 20.0
const IMPACT_DISTANCE := 24.0
const WINDUP := 0.32
const ATTACK_COOLDOWN := 0.95
const XP_REWARD := 12
const Art = preload("res://scripts/presentation/visual_art.gd")
var polished := false
const Projectile = preload("res://scripts/combat/projectile.gd")
var move_speed := SPEED
var attack_distance := ATTACK_DISTANCE
var impact_distance := IMPACT_DISTANCE
var windup_time := WINDUP
var cooldown_time := ATTACK_COOLDOWN
var xp_reward := XP_REWARD
var max_hp := 30
var attack_damage := 8
var aggro_distance := 104.0
var ranged := false
var locked_direction := Vector2.RIGHT
var state: State = State.IDLE
var hp := 30
var target
var attack_timer := 0.5
var warning_timer := 0.0
var hurt_timer := 0.0
var hit_weapon := ""
var slow_timer := 0.0
var base_hp := 30
var knockback := Vector2.ZERO
var phase := 0.0
var enemy_id: int = 0
var alerted := false
var navigation
var route := PackedVector2Array()
var route_index := 0
var replan_timer := 0.0
var planned_goal := Vector2.INF
const REPLAN_INTERVAL := 0.25
const REPLAN_DISTANCE := 16.0

func scale_for_wave(wave: int) -> void:
	max_hp = roundi(base_hp * (1.0 + 0.15 * maxi(0, wave - 1)))
	hp = max_hp

func has_clear_line(from: Vector2) -> bool:
	return navigation == null or navigation.line_clear(from, global_position)

func chase_velocity(goal: Vector2, delta: float) -> Vector2:
	if navigation == null or navigation.walk_clear(global_position, goal):
		route.clear()
		route_index = 0
		replan_timer = 0.0
		return global_position.direction_to(goal) * move_speed
	# Replan at bounded intervals; a moving target can invalidate the route.
	replan_timer -= delta
	if replan_timer <= 0.0 or (planned_goal.is_finite() and planned_goal.distance_squared_to(goal) >= REPLAN_DISTANCE * REPLAN_DISTANCE):
		route = navigation.find_path(global_position, goal)
		route_index = 0
		planned_goal = goal
		replan_timer = REPLAN_INTERVAL
	while route_index < route.size() and global_position.distance_squared_to(route[route_index]) < 0.25:
		route_index += 1
	if route_index >= route.size():
		return Vector2.ZERO
	# Skip unnecessary turns only when the complete swept path is clear.
	for i in range(route.size() - 1, route_index, -1):
		if navigation.walk_clear(global_position, route[i]):
			route_index = i
			break
	if not navigation.walk_clear(global_position, route[route_index]):
		# A knockback can invalidate a route. Replan on the next tick.
		replan_timer = 0.0
		return Vector2.ZERO
	var offset := route[route_index] - global_position
	return offset.normalized() * minf(move_speed, offset.length() / maxf(delta, 0.000001))

func _ready() -> void:
	base_hp = max_hp
	add_to_group(&"enemies")
	$Aggro.body_entered.connect(_on_aggro_entered)

func _on_aggro_entered(body: Node2D) -> void:
	if body == target:
		alerted = true

func _physics_process(delta: float) -> void:
	if state == State.DEAD:
		return
	attack_timer = maxf(0.0, attack_timer - delta)
	hurt_timer = maxf(0.0, hurt_timer - delta)
	slow_timer = maxf(0.0, slow_timer - delta)
	phase += delta * 8.0
	velocity = Vector2.ZERO
	if hurt_timer > 0.0:
		state = State.HURT
		velocity = knockback
		knockback = knockback.move_toward(Vector2.ZERO, delta * 440.0)
	elif warning_timer > 0.0:
		advance_warning(delta)
	elif is_instance_valid(target) and target.alive:
		var offset: Vector2 = target.global_position - global_position
		if offset.length() <= aggro_distance:
			alerted = true
		if alerted and offset.length() <= attack_distance and has_clear_line(target.global_position):
			state = State.ATTACK
			try_begin_attack()
		elif alerted:
			state = State.CHASE
			velocity = chase_velocity(target.global_position, delta) * (0.65 if slow_timer > 0.0 else 1.0)
		else:
			state = State.IDLE
	else:
		state = State.IDLE
	move_and_slide()
	queue_redraw()

func try_begin_attack() -> bool:
	if state == State.DEAD or hurt_timer > 0.0 or warning_timer > 0.0 or attack_timer > 0.0:
		return false
	if not is_instance_valid(target) or not target.alive:
		return false
	if global_position.distance_to(target.global_position) > attack_distance or not has_clear_line(target.global_position):
		return false
	state = State.ATTACK
	warning_timer = windup_time
	locked_direction = (target.global_position - global_position).normalized()
	if locked_direction.is_zero_approx():
		locked_direction = Vector2.RIGHT
	return true

func advance_warning(delta: float) -> void:
	if state == State.DEAD or warning_timer <= 0.0 or delta <= 0.0:
		return
	warning_timer -= delta
	if warning_timer > 0.00001:
		return
	warning_timer = 0.0
	attack_timer = cooldown_time
	if not is_instance_valid(target) or not target.alive:
		return
	if ranged:
		var bolt = Projectile.new()
		bolt.configure(global_position, locked_direction, 155.0, attack_damage, 2.0, false)
		get_parent().add_child(bolt)
	elif global_position.distance_to(target.global_position) <= impact_distance and has_clear_line(target.global_position):
		target.receive_hit(attack_damage, global_position)

func receive_hit(amount: int, source: Vector2, critical: bool = false) -> bool:
	if state == State.DEAD or amount <= 0:
		return false
	var applied := mini(hp, amount)
	hp -= applied
	alerted = true
	if warning_timer > 0.0:
		warning_timer = 0.0
		attack_timer = maxf(attack_timer, 0.35)
	damaged.emit(self, applied, critical)
	if hp <= 0:
		state = State.DEAD
		died.emit(self, xp_reward)
		queue_free()
	else:
		state = State.HURT
		hurt_timer = 0.14
		knockback = (global_position - source).normalized() * 65.0
	return true

func draw_warning() -> void:
	if warning_timer > 0.0:
		if ranged:
			var end := locked_direction * 145.0
			draw_line(Vector2.ZERO, end, Color(0.88, 0.48, 0.91, 0.65), 2.0)
			draw_circle(end, 3.0, Color("e8b3fa"))
			return
		var progress := 1.0 - clampf(warning_timer / windup_time, 0.0, 1.0)
		draw_circle(Vector2.ZERO, impact_distance, Color(0.95, 0.22, 0.13, 0.13 + progress * 0.15))
		draw_arc(Vector2.ZERO, impact_distance, 0.0, TAU, 32, Color("f28c60"), 1.5)
		draw_arc(Vector2.ZERO, impact_distance, -PI / 2.0, -PI / 2.0 + TAU * progress, 32, Color("ffdd8f"), 2.5)

func draw_hp() -> void:
	if slow_timer > 0.0:
		draw_arc(Vector2.ZERO, 11.0, 0.0, TAU, 20, Color("83c3ff"), 1.0)
	draw_rect(Rect2(-10, -16, 20, 3), Color("29242c"))
	draw_rect(Rect2(-10, -16, 20.0 * float(hp) / max_hp, 3), Color("cd6868"))
