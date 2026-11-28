extends SceneTree

const Forest = preload("res://scenes/forest.tscn")
const Stats = preload("res://scripts/core/player_stats.gd")
const Combat = preload("res://scripts/combat/combat.gd")
const Player = preload("res://scripts/player/player.gd")
const Slime = preload("res://scripts/enemy/slime.gd")
var failures := 0
var checks := 0
var observed: Array[Dictionary] = []
var truths: Array[Dictionary] = []

func _initialize() -> void:
	call_deferred("_run")

func check(condition: bool, description: String) -> void:
	checks += 1
	if condition:
		print("PASS: ", description)
	else:
		failures += 1
		printerr("FAIL: ", description)

func complete_attack(player) -> void:
	player.try_attack(Vector2.RIGHT)
	player.advance_action(Player.WINDUP)
	player.advance_action(Player.RECOVERY)

func _run() -> void:
	var stats = Stats.new()
	stats.grant_exp(36)
	check(stats.level == 2 and stats.exp == 0 and stats.max_hp == 115 and stats.damage == 15, "level threshold and rewards")
	check(Combat.in_arc(Vector2.ZERO, Vector2.RIGHT, Vector2(25, 0)), "forward target in arc")
	check(not Combat.in_arc(Vector2.ZERO, Vector2.RIGHT, Vector2(-25, 0)), "rear target rejected")
	check(not Combat.in_arc(Vector2.ZERO, Vector2.RIGHT, Vector2(50, 0)), "distant target rejected")
	check(stats.spend_stamina(30.0) and is_equal_approx(stats.stamina, 70.0), "stamina debit")
	check(not stats.spend_stamina(80.0) and is_equal_approx(stats.stamina, 70.0), "insufficient stamina leaves balance unchanged")
	stats.restore_stamina(1000.0)
	check(is_equal_approx(stats.stamina, 100.0), "stamina cap")
	var world = Forest.instantiate()
	root.add_child(world)
	world.smoke_mode = true
	world.set_physics_process(false)
	var player = world.player
	player.set_physics_process(false)
	# Disable RNG only for legacy three-hit assertions; force crit separately.
	player.crit_chance = 0.0
	var enemies := get_nodes_in_group(&"enemies")
	check(enemies.size() == 4, "initial wave has four enemies")
	if enemies.size() != 4:
		_finish(world)
		return
	for enemy in enemies:
		enemy.set_physics_process(false)
	check(not world.gateway.enabled, "research disabled by default")
	world.gateway.observation_event.connect(func(record: Dictionary): observed.append(record))
	world.gateway.truth_record.connect(func(record: Dictionary): truths.append(record))
	complete_attack(player)
	check(observed.is_empty() and truths.is_empty(), "normal play does not emit research records")
	world.gateway.enabled = true
	check(player.try_attack(Vector2.RIGHT), "attack intent accepted")
	check(observed.size() == 1 and truths.is_empty(), "intent precedes truth")
	check(not player.try_attack(Vector2.RIGHT) and not player.try_roll(Vector2.RIGHT), "windup blocks duplicate attack and roll")
	player.advance_action(0.05)
	check(truths.is_empty(), "no early impact")
	player.advance_action(0.05)
	check(observed.size() == 1 and truths.size() == 1, "impact emits one paired record")
	if observed.size() == 1 and truths.size() == 1:
		check(not observed[0].has("true_outcome") and not observed[0].has("state"), "public record excludes truth")
		check(observed[0]["action_id"] == truths[0]["action_id"] and not truths[0]["true_outcome"], "miss label and action join")
	check(not player.try_attack(Vector2.RIGHT), "recovery blocks attack")
	player.advance_action(Player.RECOVERY)
	check(player.action == Player.Action.READY and truths.size() == 1, "recovery ends without duplicate truth")
	# Roll checks, including independent action ID and invulnerability.
	var old_hp: int = player.stats.hp
	check(player.try_roll(Vector2.RIGHT), "roll accepted")
	check(is_equal_approx(player.stats.stamina, 70.0), "roll consumes 30 stamina")
	check(not player.receive_hit(8, player.global_position - Vector2.RIGHT) and player.stats.hp == old_hp, "roll rejects damage")
	check(not player.try_attack(Vector2.RIGHT) and not player.try_roll(Vector2.RIGHT), "roll blocks attack and re-roll")
	check(observed.size() == 2 and truths.size() == 2, "roll has independent research pair")
	if observed.size() == 2 and truths.size() == 2:
		check(observed[1]["action_type"] == "roll" and observed[1]["action_id"] == truths[1]["action_id"] and truths[1]["true_outcome"], "roll label is accepted transition")
	player.advance_action(Player.ROLL_TIME)
	check(player.action == Player.Action.READY and is_equal_approx(player.stats.stamina, 70.0), "roll ends before regeneration")
	player.advance_action(0.20)
	check(is_equal_approx(player.stats.stamina, 70.0), "regen delay enforced")
	player.advance_action(0.30)
	check(is_equal_approx(player.stats.stamina, 71.68), "stamina regeneration uses elapsed time after delay")
	player.stats.stamina = 29.0
	check(not player.try_roll(Vector2.RIGHT) and is_equal_approx(player.stats.stamina, 29.0), "low stamina rejects roll")
	player.stats.restore_stamina(100.0)
	# Hit timing and crit damage on a real enemy.
	var first = enemies[0]
	first.global_position = player.global_position + Vector2(25, 0)
	player.crit_chance = 1.0
	check(player.try_attack(Vector2.RIGHT), "forced critical attack starts")
	check(first.hp == 30, "enemy HP unchanged during windup")
	player.advance_action(Player.WINDUP)
	check(first.hp == 12, "critical damage is 18 from base 12")
	check(world.feedback.shake_strength >= 3.0, "critical triggers stronger shake")
	player.advance_action(Player.RECOVERY)
	player.crit_chance = 0.0
	# Keep original noncritical three-hit kill invariant on a fresh enemy.
	first.global_position = player.global_position + Vector2(100, 0)
	var second = enemies[1]
	second.global_position = player.global_position + Vector2(25, 0)
	complete_attack(player)
	check(second.hp == 18, "normal damage is 12")
	complete_attack(player)
	check(second.hp == 6, "second normal hit leaves 6 HP")
	complete_attack(player)
	check(second.is_queued_for_deletion(), "third normal hit kills fresh slime")
	# Warning has no early hit; leaving the impact radius avoids damage.
	var third = enemies[2]
	third.global_position = player.global_position + Vector2(18, 0)
	third.attack_timer = 0.0
	check(third.try_begin_attack(), "enemy warning begins")
	third.advance_warning(0.15)
	check(player.stats.hp == old_hp, "warning causes no early damage")
	third.global_position = player.global_position + Vector2(50, 0)
	third.advance_warning(0.17)
	check(player.stats.hp == old_hp and third.warning_timer == 0.0, "leaving impact range avoids attack")
	third.global_position = player.global_position + Vector2(18, 0)
	third.attack_timer = 0.0
	check(third.try_begin_attack(), "second warning begins")
	check(player.try_roll(Vector2.RIGHT), "roll during enemy warning")
	third.advance_warning(Slime.WINDUP)
	check(player.stats.hp == old_hp, "enemy impact rejected during roll")
	player.advance_action(Player.ROLL_TIME)
	third.attack_timer = 0.0
	check(third.try_begin_attack(), "third warning begins")
	third.advance_warning(Slime.WINDUP)
	check(player.stats.hp == old_hp - 8, "in-range enemy impact deals damage")
	check(not player.receive_hit(8, third.global_position), "post-hit invulnerability rejects second hit")
	third.attack_timer = 0.0
	check(third.try_begin_attack(), "fourth warning begins")
	third.receive_hit(1, player.global_position)
	check(third.warning_timer == 0.0, "damage interrupts enemy warning")
	third.advance_warning(Slime.WINDUP)
	check(player.stats.hp == old_hp - 8, "interrupted warning does not attack")
	# Kill all remaining enemies without modifying production damage/XP settings.
	for enemy in enemies:
		if enemy.is_queued_for_deletion():
			continue
		for other in enemies:
			if not other.is_queued_for_deletion():
				other.global_position = player.global_position + Vector2(-100, 0)
		enemy.global_position = player.global_position + Vector2(25, 0)
		for hit in range(3):
			if enemy.is_queued_for_deletion():
				break
			complete_attack(player)
		check(enemy.is_queued_for_deletion(), "remaining enemy %d killed" % enemy.enemy_id)
	check(world.kills == 4 and world.remaining == 0, "all kills counted once")
	check(player.stats.level == 2 and player.stats.exp == 12, "XP propagated to player")
	check(world.wave_delay > 0, "next wave scheduled")
	world._physics_process(2.0)
	check(world.wave == 2 and world.remaining == 4, "next wave spawned")
	world.feedback._process(1.0)
	check(world.feedback.camera.offset == Vector2.ZERO, "shake restores camera offset")
	player.immune_timer = 0.0
	check(player.receive_hit(8, player.global_position - Vector2.RIGHT), "first damage applied")
	check(not player.receive_hit(8, player.global_position - Vector2.RIGHT), "invulnerability rejects second hit")
	player.immune_timer = 0.0
	var records_before := truths.size()
	check(player.try_attack(Vector2.RIGHT), "attack begins before lethal damage")
	player.receive_hit(999, player.global_position - Vector2.RIGHT)
	check(not player.alive and world.ended and world.hud.game_over, "death propagates to HUD")
	check(truths.size() == records_before + 1 and not truths.back()["true_outcome"], "death cancels pending attack with false label")
	player.advance_action(1.0)
	check(truths.size() == records_before + 1, "dead player cannot resolve attack again")
	_finish(world)

func _finish(world) -> void:
	world.queue_free()
	print("SHADOWFALL_SMOKE: ", "PASS" if failures == 0 else "FAIL", " failures=", failures, " checks=", checks)
	quit(0 if failures == 0 else 1)
