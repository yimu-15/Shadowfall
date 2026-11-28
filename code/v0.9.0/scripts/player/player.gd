extends CharacterBody2D

signal attack_started(aim: Vector2)
signal attack_finished(hit_count: int)
signal roll_started(direction: Vector2)
signal skill_started(slot: int, aim: Vector2)
signal skill_finished(slot: int, hit_count: int)
signal damaged(amount: int)
signal died

enum Action { READY, WINDUP, RECOVERY, ROLL }
const Stats = preload("res://scripts/core/player_stats.gd")
const Combat = preload("res://scripts/combat/combat.gd")
const Skills = preload("res://scripts/combat/skills.gd")
const Projectile = preload("res://scripts/combat/projectile.gd")
const Effects = preload("res://scripts/combat/gear_effects.gd")
const Art = preload("res://scripts/presentation/visual_art.gd")
var polished := false
const Difficulty = preload("res://scripts/core/difficulty.gd")
var difficulty_id := "normal"
const Profile = preload("res://scripts/combat/weapon_profile.gd")
const Progress = preload("res://scripts/combat/skill_progress.gd")
var progress = Progress.new()
var weapon_id := ""
var armor_id := ""
var flash_radius := 48.0
var flash_slot := 0
var flash_weapon := ""
var slash_weapon := ""
var staff_beam_end := Vector2.ZERO

func enable_expanded() -> void:
	progress.enable_expanded()
	while skill_cooldowns.size() < progress.unlocked.size():
		skill_cooldowns.append(0.0)

const SPEED := 105.0
const WINDUP := 0.10
const RECOVERY := 0.26
const SLASH_TIME := 0.17
const IFRAME := 0.65
const ROLL_TIME := 0.22
const ROLL_SPEED := 235.0
const ROLL_COST := 30.0
const REGEN_DELAY := 0.65
const REGEN_RATE := 24.0
const CRIT_MULTIPLIER := 1.5
const EPS := 0.00001

var inventory_open := false
var safe_zone := false
var selected_skill := 0
var skill_cooldowns: Array[float] = [0.0, 0.0, 0.0]
var skill_flash := 0.0
var stats = Stats.new()
var action: Action = Action.READY
var action_timer := 0.0
var facing := Vector2.RIGHT
var locked_aim := Vector2.RIGHT
var roll_direction := Vector2.RIGHT
var slash_timer := 0.0
var hurt_timer := 0.0
var immune_timer := 0.0
var regen_delay := 0.0
var knockback := Vector2.ZERO
var walk_phase := 0.0
var alive := true
var combat_rng := RandomNumberGenerator.new()
# Public for deterministic unit testing. Normal gameplay keeps 0.15.
var crit_chance := 0.15

func _physics_process(delta: float) -> void:
	if not alive:
		velocity = Vector2.ZERO
		queue_redraw()
		return
	var direction := Vector2.ZERO if inventory_open else Input.get_vector(&"move_left", &"move_right", &"move_up", &"move_down")
	# Resolve a roll after its final movement tick, not before it.
	var was_rolling := action == Action.ROLL
	if not was_rolling:
		advance_action(delta)
	if action == Action.READY and direction.length_squared() > 0.0:
		facing = direction.normalized()
	if not inventory_open and Input.is_action_just_pressed(&"roll"):
		try_roll(direction)
	if not inventory_open and Input.is_action_just_pressed(&"skill_1"):
		selected_skill = 0
	if not inventory_open and Input.is_action_just_pressed(&"skill_2"):
		selected_skill = 1
	if not inventory_open and Input.is_action_just_pressed(&"skill_3") and progress.can_cast(2):
		selected_skill = 2
	if not inventory_open:
		for i in range(3, progress.unlocked.size()):
			if Input.is_action_just_pressed(StringName("skill_%d" % (i + 1))) and progress.can_cast(i):
				selected_skill = i
	if not inventory_open and Input.is_action_just_pressed(&"special"):
		try_skill(selected_skill, get_global_mouse_position() - global_position)
	if not inventory_open and Input.is_action_pressed(&"attack"):
		try_attack(get_global_mouse_position() - global_position)
	if action == Action.ROLL:
		velocity = roll_direction * ROLL_SPEED
	else:
		var speed_scale := 1.0 if action == Action.READY else 0.45
		velocity = direction * SPEED * speed_scale + knockback
		knockback = knockback.move_toward(Vector2.ZERO, delta * 650.0)
	walk_phase += delta * (14.0 if velocity.length_squared() > 25.0 else 3.0)
	move_and_slide()
	if was_rolling:
		advance_action(delta)
	elif action == Action.ROLL:
		# Other timers were advanced before input; only consume roll movement time here.
		action_timer = maxf(0.0, action_timer - delta)
	queue_redraw()

# This is also the deterministic timing seam used by the headless tests.
func advance_action(delta: float) -> void:
	if not alive or delta <= 0.0:
		return
	for i in range(skill_cooldowns.size()):
		skill_cooldowns[i] = maxf(0.0, skill_cooldowns[i] - delta)
	stats.restore_mp(delta * Skills.MP_REGEN)
	skill_flash = maxf(0.0, skill_flash - delta)
	slash_timer = maxf(0.0, slash_timer - delta)
	hurt_timer = maxf(0.0, hurt_timer - delta)
	immune_timer = maxf(0.0, immune_timer - delta)
	var regen_time := maxf(0.0, delta - regen_delay)
	regen_delay = maxf(0.0, regen_delay - delta)
	if action != Action.ROLL:
		stats.restore_stamina(regen_time * REGEN_RATE)
	if action == Action.READY:
		return
	action_timer -= delta
	if action_timer > EPS:
		return
	if action == Action.WINDUP:
		# Lock the aim at intent; resolve exactly once at impact.
		action = Action.RECOVERY
		action_timer = maxf(0.0, Profile.recovery(weapon_id) + action_timer)
		slash_timer = SLASH_TIME
		var critical := combat_rng.randf() < crit_chance
		var damage: int = roundi(float(stats.effective_damage()) * CRIT_MULTIPLIER) if critical else stats.effective_damage()
		slash_weapon = weapon_id
		if Profile.single_target(slash_weapon):
			var query := PhysicsRayQueryParameters2D.create(global_position, global_position + locked_aim * Profile.reach(slash_weapon), 1)
			var wall := get_world_2d().direct_space_state.intersect_ray(query)
			var endpoint: Vector2 = wall.get("position", global_position + locked_aim * Profile.reach(slash_weapon))
			staff_beam_end = endpoint - global_position
		var hits := Combat.strike(get_tree(), global_position, locked_aim, damage, critical, weapon_id)
		attack_finished.emit(hits)
		if action_timer <= EPS:
			action = Action.READY
	else:
		action = Action.READY
		action_timer = 0.0

func try_attack(direction: Vector2) -> bool:
	if safe_zone or not alive or action != Action.READY:
		return false
	if direction.length_squared() > 0.0001:
		facing = direction.normalized()
	locked_aim = facing
	action = Action.WINDUP
	action_timer = Profile.windup(weapon_id)
	attack_started.emit(locked_aim)
	return true

func try_skill(slot: int, direction: Vector2) -> bool:
	if safe_zone or not alive or action != Action.READY or not progress.can_cast(slot):
		return false
	if skill_cooldowns[slot] > EPS or stats.mp < Skills.cost(slot):
		return false
	if direction.length_squared() > 0.0001:
		facing = direction.normalized()
	skill_started.emit(slot, facing)
	stats.spend_mp(Skills.cost(slot))
	skill_cooldowns[slot] = Skills.cooldown(slot)
	action = Action.RECOVERY
	action_timer = Skills.RECOVERY
	var hits := 0
	if slot != 1 and slot != 5:
		skill_flash = Skills.FLASH_TIME
		flash_radius = progress.reach(slot)
		flash_slot = slot
		flash_weapon = weapon_id
		hits = Combat.radial_strike(get_tree(), global_position, flash_radius, progress.power(slot, stats.effective_damage()), weapon_id, stats if slot == 4 else null)
	else:
		var bolt = Projectile.new()
		bolt.weapon_id = weapon_id
		var rate := 280.0 if slot == 5 else 240.0
		bolt.sword_wave = slot == 5
		bolt.configure(global_position, facing, rate, progress.power(slot, stats.effective_damage()), progress.reach(slot) / rate, true)
		get_parent().add_child(bolt)
	skill_finished.emit(slot, hits)
	return true

func try_roll(direction: Vector2) -> bool:
	if not alive or action != Action.READY or not stats.spend_stamina(ROLL_COST):
		return false
	roll_direction = direction.normalized() if direction.length_squared() > 0.0001 else facing
	facing = roll_direction
	knockback = Vector2.ZERO
	action = Action.ROLL
	action_timer = ROLL_TIME
	regen_delay = REGEN_DELAY
	roll_started.emit(roll_direction)
	return true

func receive_hit(amount: int, source: Vector2) -> bool:
	if safe_zone or not alive or action == Action.ROLL or immune_timer > 0.0 or amount <= 0:
		return false
	immune_timer = IFRAME
	hurt_timer = 0.18
	knockback = (global_position - source).normalized() * 95.0
	var applied: int = stats.take_damage(Difficulty.incoming(amount,difficulty_id))
	damaged.emit(applied)
	if stats.hp <= 0:
		alive = false
		var pending := action == Action.WINDUP
		action = Action.READY
		action_timer = 0.0
		velocity = Vector2.ZERO
		if pending:
			attack_finished.emit(0)
		set_deferred("collision_layer", 0)
		set_deferred("collision_mask", 0)
		died.emit()
	return true

func _draw() -> void:
	draw_rect(Rect2(-9, 6, 18, 5), Color(0.03, 0.05, 0.06, 0.65))
	if not alive:
		draw_rect(Rect2(-9, -3, 18, 7), Color("4d536b"))
		return
	if action == Action.ROLL:
		for i in range(1, 4):
			var trail := -roll_direction * float(i * 7)
			draw_rect(Rect2(trail + Vector2(-5, -5), Vector2(10, 10)), Color(0.49, 0.75, 0.85, 0.35 / i))
		draw_circle(Vector2.ZERO, 9.0, Color("85b5c9"))
		draw_line(-roll_direction * 6.0, roll_direction * 7.0, Color("e0dfce"), 2.0)
		return
	if skill_flash > 0.0:
		var alpha := skill_flash / Skills.FLASH_TIME
		var tint := Effects.tint(flash_weapon, Color("9fe4ff") if flash_slot == 0 else Color("ffe477"))
		draw_arc(Vector2.ZERO, flash_radius, 0.0, TAU, 48, Color(tint, alpha), 3.0)
		if flash_slot == 3 or flash_slot == 4:
			var inner := Color("ff8248") if flash_slot == 3 else Color("8ce0a0")
			for i in range(12):
				var ray := Vector2.from_angle(i * TAU / 12.0)
				draw_line(ray * flash_radius * 0.48, ray * flash_radius * 0.88, Color(inner, alpha), 3.0)
		if flash_slot == 2 or flash_weapon == "sunforged_blade":
			for i in range(12):
				var ray := Vector2.from_angle(i * TAU / 12.0)
				draw_line(ray * flash_radius * 0.65, ray * flash_radius, Color(tint, alpha), 2.0)
		if flash_weapon in ["shadowfang", "sunforged_blade", "ember_staff", "dusk_twins"]:
			draw_arc(Vector2.ZERO, flash_radius * 0.80, 0.0, TAU, 40, Color(tint, alpha), 1.5)
		if flash_weapon in ["moonsteel_blade", "iron_greatsword", "dusk_twins"]:
			for i in range(8):
				draw_circle(Vector2.from_angle(i * TAU / 8.0) * flash_radius, 3.0, Color(tint, alpha))
	var bob := floorf(sin(walk_phase) * (1.0 if velocity.length() < 5.0 else 2.0))
	var cloak := Effects.tint(armor_id, Color("6b507f")) if not armor_id.is_empty() else Color("6b507f")
	if hurt_timer > 0.0:
		draw_arc(Vector2.ZERO, 13.0, 0.0, TAU, 24, Color(Effects.tint(armor_id, Color("ff9292")), hurt_timer / 0.18), 2.0)
		cloak = cloak.lightened(0.45)
	if polished:
		Art.player_body(self, cloak, facing, walk_phase, velocity.length_squared() > 25.0, hurt_timer > 0.0, action == Action.WINDUP)
	else:
		draw_rect(Rect2(-6, -3 + bob, 12, 13), Color("211c32"))
		draw_rect(Rect2(-5, -4 + bob, 10, 10), cloak)
		draw_rect(Rect2(-4, -12 + bob, 8, 8), Color("abb5b5"))
		draw_rect(Rect2(-3, -9 + bob, 6, 3), Color("38394b"))
		draw_rect(Rect2(-4, 8, 3, 4), Color("29313c"))
		draw_rect(Rect2(1, 8, 3, 4), Color("29313c"))
	var sword_dir := locked_aim.rotated(-0.8) if action == Action.WINDUP else facing
	if polished and slash_timer > 0.0:
		sword_dir = locked_aim.rotated(lerpf(-0.9, 1.0, 1.0 - slash_timer / SLASH_TIME))
	var held_tint := Effects.tint(weapon_id, Color("cbd8d5"))
	var held_length := 27.0 if weapon_id in ["iron_greatsword", "ember_staff"] else 20.0
	draw_line(sword_dir * 9.0, sword_dir * held_length, held_tint, 4.0 if weapon_id == "iron_greatsword" else 3.0)
	if polished:
		draw_line(sword_dir * 6.0, sword_dir * 10.0, Color("725b43"), 3.5, true)
		var cross := sword_dir.orthogonal() * 3.0
		draw_line(sword_dir * 10.0 - cross, sword_dir * 10.0 + cross, held_tint.lightened(0.35), 1.6, true)
		draw_line(sword_dir * 12.0, sword_dir * held_length, held_tint.lightened(0.45), 1.0, true)
	if weapon_id == "ember_staff":
		draw_circle(sword_dir * held_length, 4.0, held_tint)
	elif weapon_id == "dusk_twins":
		var off := sword_dir.rotated(1.0)
		draw_line(off * 8.0, off * 19.0, held_tint, 3.0)
	if slash_timer > 0.0:
		var angle := locked_aim.angle()
		var alpha := slash_timer / SLASH_TIME
		var radius := Profile.reach(slash_weapon) - 5.0
		var half := Profile.half_angle(slash_weapon)
		var tint := Effects.tint(slash_weapon, Color("e6ebbd"))
		if Profile.single_target(slash_weapon):
			draw_line(Vector2.ZERO, staff_beam_end, Color(tint, alpha), 4.0)
			draw_line(Vector2.ZERO, staff_beam_end, Color(1.0, 0.9, 0.7, alpha), 1.0)
			return
		draw_arc(Vector2.ZERO, radius, angle - half, angle + half, 24, Color(tint, alpha), 5.0)
		draw_arc(Vector2.ZERO, radius - 5.0, angle - half, angle + half, 24, Color(0.72, 0.82, 0.95, alpha), 2.0)
		if slash_weapon == "dusk_twins":
			draw_arc(Vector2.ZERO, radius - 10.0, angle - half, angle + half, 20, Color(tint, alpha), 2.0)

		if slash_weapon == "shadowfang" or slash_weapon == "sunforged_blade":
			draw_arc(Vector2.ZERO, 38, angle - Combat.HALF_ANGLE, angle + Combat.HALF_ANGLE, 20, Color(Effects.tint(slash_weapon, Color.WHITE), alpha), 2.0)
		if slash_weapon in ["moonsteel_blade", "sunforged_blade", "iron_greatsword", "dusk_twins"]:
			for i in range(5):
				var ray := Vector2.from_angle(angle - 0.8 + i * 0.4)
				draw_line(ray * (radius - 5.0), ray * (radius + 4.0), Color(Effects.tint(slash_weapon, Color.WHITE), alpha), 2.0)
