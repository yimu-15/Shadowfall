extends "res://scripts/enemy/enemy_base.gd"

signal stage_changed(stage: int)
const Zh = preload("res://scripts/ui/zh_cn.gd")
const MAX_HEALTH := 600
const FIRST_THRESHOLD := 420
const SECOND_THRESHOLD := 210
const TRANSITION_TIME := 0.9
const ROOM_LEFT := 648.0
var stage := 1
var transition_timer := 0.0
var sequence := 0
var pattern := "slam"
var flash_timer := 0.0

func _ready() -> void:
	max_hp = MAX_HEALTH
	hp = max_hp
	move_speed = 39.0
	aggro_distance = 360.0
	xp_reward = 120
	attack_timer = 0.6
	alerted = true
	super._ready()

func _physics_process(delta: float) -> void:
	if state == State.DEAD:
		return
	phase += delta * 8.0
	flash_timer = maxf(0.0, flash_timer - delta)
	slow_timer = maxf(0.0, slow_timer - delta)
	# Unlike ordinary enemies, control effects do not stun or displace the boss.
	knockback = Vector2.ZERO
	velocity = Vector2.ZERO
	if transition_timer > 0.0:
		transition_timer = maxf(0.0, transition_timer - delta)
		queue_redraw()
		return
	if not is_instance_valid(target) or not target.alive or target.global_position.x < ROOM_LEFT:
		warning_timer = 0.0
		state = State.IDLE
		queue_redraw()
		return
	attack_timer = maxf(0.0, attack_timer - delta)
	if warning_timer > 0.0:
		advance_warning(delta)
	else:
		var next := next_pattern()
		var reach := start_range(next)
		if global_position.distance_to(target.global_position) <= reach and has_clear_line(target.global_position):
			try_begin_attack()
		else:
			state = State.CHASE
			velocity = chase_velocity(target.global_position, delta) * (0.65 if slow_timer > 0.0 else 1.0)
			if global_position.x + velocity.x * delta < ROOM_LEFT:
				velocity.x = 0.0
	move_and_slide()
	queue_redraw()

func next_pattern() -> String:
	if stage == 1: return "slam"
	if stage == 2: return "slam" if sequence % 2 == 0 else "fan"
	return "shock" if sequence % 2 == 0 else "ring"

func start_range(kind: String) -> float:
	match kind:
		"slam": return 36.0
		"shock": return 55.0
		"fan": return 150.0
		"ring": return 125.0
	return 0.0

func try_begin_attack() -> bool:
	if state == State.DEAD or transition_timer > 0.0 or warning_timer > 0.0 or attack_timer > 0.0:
		return false
	if not is_instance_valid(target) or not target.alive or target.global_position.x < ROOM_LEFT:
		return false
	var next := next_pattern()
	if global_position.distance_to(target.global_position) > start_range(next) or not has_clear_line(target.global_position):
		return false
	pattern = next
	sequence += 1
	state = State.ATTACK
	locked_direction = global_position.direction_to(target.global_position)
	if locked_direction.is_zero_approx(): locked_direction = Vector2.RIGHT
	match pattern:
		"slam":
			impact_distance = 44.0
			attack_damage = 24 if stage == 1 else 30
			windup_time = 0.75 if stage == 1 else 0.65
			cooldown_time = 1.05
		"fan":
			attack_damage = 18
			windup_time = 0.70
			cooldown_time = 1.30
		"shock":
			impact_distance = 72.0
			attack_damage = 36
			windup_time = 0.90
			cooldown_time = 1.10
		"ring":
			attack_damage = 20
			windup_time = 0.85
			cooldown_time = 1.45
	warning_timer = windup_time
	return true

func shot_directions() -> PackedVector2Array:
	var directions := PackedVector2Array()
	if pattern == "fan":
		for i in range(-1, 2):
			directions.append(locked_direction.rotated(i * 0.22))
	elif pattern == "ring":
		for i in range(12):
			directions.append(locked_direction.rotated(i * TAU / 12.0))
	return directions

func advance_warning(delta: float) -> void:
	if state == State.DEAD or warning_timer <= 0.0 or delta <= 0.0 or transition_timer > 0.0:
		return
	warning_timer -= delta
	if warning_timer > 0.00001: return
	warning_timer = 0.0
	attack_timer = cooldown_time
	if not is_instance_valid(target) or not target.alive or target.global_position.x < ROOM_LEFT: return
	if pattern == "fan" or pattern == "ring":
		for aim in shot_directions():
			var bolt = Projectile.new()
			bolt.configure(global_position, aim, 165.0, attack_damage, 2.0, false)
			get_parent().add_child(bolt)
	elif global_position.distance_to(target.global_position) <= impact_distance and has_clear_line(target.global_position):
		target.receive_hit(attack_damage, global_position)

func receive_hit(amount: int, _source: Vector2, critical: bool = false) -> bool:
	if state == State.DEAD or amount <= 0 or transition_timer > 0.0:
		hit_weapon = ""
		return false
	# Cap each crossing at its boundary; no phase can be skipped by burst damage.
	var floor_hp := FIRST_THRESHOLD if stage == 1 else (SECOND_THRESHOLD if stage == 2 else 0)
	var applied := mini(amount, hp - floor_hp)
	if applied <= 0: return false
	hp -= applied
	flash_timer = 0.14
	damaged.emit(self, applied, critical)
	if hp == 0:
		state = State.DEAD
		warning_timer = 0.0
		died.emit(self, xp_reward)
		queue_free()
	elif stage < 3 and hp == floor_hp:
		stage += 1
		sequence = 0
		warning_timer = 0.0
		transition_timer = TRANSITION_TIME
		attack_timer = 0.35
		state = State.IDLE
		stage_changed.emit(stage)
	queue_redraw()
	return true

func encounter_snapshot() -> Dictionary:
	return {"hp":hp,"max_hp":max_hp,"stage":stage,"pattern":pattern,"warning":warning_timer,"transition":transition_timer,"sequence":sequence}

func _draw() -> void:
	var tint := Color("b38be5") if stage == 1 else (Color("ed9d72") if stage == 2 else Color("f0c86b"))
	if warning_timer > 0.0:
		if pattern == "fan" or pattern == "ring":
			for aim in shot_directions():
				draw_line(Vector2.ZERO,aim * 165.0,Color(tint,0.6),1.5,true)
		else:
			draw_warning()
	if transition_timer > 0.0:
		draw_circle(Vector2.ZERO,28.0,Color(tint,0.18))
		draw_arc(Vector2.ZERO,28.0,0.0,TAU,48,tint,2.5,true)
	draw_circle(Vector2.ZERO,8.0,Color("26202f"))
	draw_arc(Vector2.ZERO,8.0,0.0,TAU,24,Color(tint,0.7),1.0)
	Art.enemy_body(self,"elite",phase,velocity.length_squared()>25.0,warning_timer>0.0,flash_timer>0.0)
	# Crown and shoulder sigils distinguish the boss from ordinary elites.
	draw_colored_polygon(PackedVector2Array([Vector2(-9,-14),Vector2(-9,-22),Vector2(-4,-17),Vector2(0,-25),Vector2(4,-17),Vector2(9,-22),Vector2(9,-14)]),tint)
	draw_circle(Vector2(0,-3),3.0,tint)
	draw_string(Zh.FONT,Vector2(-40,-29),"暗影领主",HORIZONTAL_ALIGNMENT_CENTER,80,11,tint)
