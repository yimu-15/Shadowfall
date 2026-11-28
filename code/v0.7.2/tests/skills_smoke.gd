extends SceneTree

const Forest = preload("res://scenes/forest.tscn")
const Stats = preload("res://scripts/core/player_stats.gd")
const Player = preload("res://scripts/player/player.gd")
const Skills = preload("res://scripts/combat/skills.gd")
const Projectile = preload("res://scripts/combat/projectile.gd")
const Skeleton = preload("res://scripts/enemy/skeleton.gd")
const Archer = preload("res://scripts/enemy/archer.gd")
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

func make_bolt(world, origin: Vector2, direction: Vector2, friendly: bool, duration: float = 1.0):
	var bolt = Projectile.new()
	bolt.configure(origin, direction, 240.0, 21 if friendly else 10, duration, friendly)
	world.actors.add_child(bolt)
	bolt.set_physics_process(false)
	return bolt

func _run() -> void:
	var stats = Stats.new()
	check(is_equal_approx(stats.mp, 60.0), "initial MP")
	check(stats.spend_mp(18.0) and is_equal_approx(stats.mp, 42.0), "MP debit")
	check(not stats.spend_mp(43.0) and is_equal_approx(stats.mp, 42.0), "insufficient MP atomic rejection")
	check(not stats.spend_mp(0.0), "nonpositive MP debit rejected")
	stats.restore_mp(1000.0)
	check(is_equal_approx(stats.mp, 60.0), "MP cap")
	var world = Forest.instantiate()
	root.add_child(world)
	world.smoke_mode = true
	world.set_physics_process(false)
	var player = world.player
	player.set_physics_process(false)
	var enemies := get_nodes_in_group(&"enemies")
	check(enemies.size() == 4, "four enemies in initial wave")
	if enemies.size() != 4:
		_finish(world)
		return
	for enemy in enemies:
		enemy.set_physics_process(false)
		enemy.global_position = Vector2(390, 90)
	player.global_position = Vector2(240, 149)
	var first = enemies[0]
	var second = enemies[1]
	first.global_position = Vector2(270, 149)
	second.global_position = Vector2(210, 149)
	world.gateway.observation_event.connect(func(record: Dictionary): observed.append(record))
	world.gateway.truth_record.connect(func(record: Dictionary): truths.append(record))
	world.gateway.enabled = true
	check(not player.try_skill(-1, Vector2.RIGHT) and not player.try_skill(2, Vector2.RIGHT), "invalid or locked skill slots rejected")
	check(player.try_skill(0, Vector2.RIGHT), "nova cast accepted")
	check(is_equal_approx(player.stats.mp, 42.0), "nova consumes 18 MP")
	check(first.hp == 12 and second.hp == 12 and enemies[2].hp == 30, "nova hits both directions within radius only")
	check(is_equal_approx(player.skill_cooldowns[0], 2.4) and player.skill_cooldowns[1] == 0.0, "independent cooldowns")
	check(not player.try_attack(Vector2.RIGHT) and not player.try_roll(Vector2.RIGHT) and not player.try_skill(1, Vector2.RIGHT), "cast recovery blocks other actions")
	check(observed.size() == 1 and truths.size() == 1, "nova one paired record")
	if observed.size() == 1 and truths.size() == 1:
		check(observed[0]["action_id"] == truths[0]["action_id"] and observed[0]["action_type"] == "cast_skill" and not observed[0].has("state") and not observed[0].has("true_outcome"), "public skill event excludes truth")
		check(truths[0]["true_outcome"] and truths[0]["state"]["immediate_hit_count"] == 2, "nova truth records cast commit and hits separately")
	player.advance_action(Skills.RECOVERY)
	check(is_equal_approx(player.stats.mp, 43.5), "MP regeneration uses elapsed time")
	check(not player.try_skill(0, Vector2.RIGHT), "nova cooldown rejects cast")
	player.stats.mp = 11.0
	check(not player.try_skill(1, Vector2.RIGHT) and is_equal_approx(player.stats.mp, 11.0) and observed.size() == 1, "low MP rejects without side effects")
	player.stats.mp = 60.0
	check(player.try_skill(1, Vector2.RIGHT), "bolt cast accepted")
	check(is_equal_approx(player.stats.mp, 48.0) and first.hp == 12, "bolt commits before projectile impact")
	var bolts := get_nodes_in_group(&"projectiles")
	check(bolts.size() == 1, "one player projectile spawned")
	if bolts.size() != 1:
		_finish(world)
		return
	var bolt = bolts[0]
	bolt.set_physics_process(false)
	check(observed.size() == 2 and truths.size() == 2 and truths.back()["true_outcome"] and truths.back()["state"]["immediate_hit_count"] == 0, "bolt cast truth is not hit truth")
	# Wait for PhysicsServer transforms, then query the actual collision space.
	await physics_frame
	await physics_frame
	bolt._physics_process(0.25)
	check(bolt.spent and first.is_queued_for_deletion() and world.kills == 1, "swept ray hits real enemy and grants one kill")
	check(not bolt.resolve_collision(second) and second.hp == 12, "spent projectile cannot hit twice")
	# Enemy projectile, real wall, expiration; isolate geometry from enemy bodies.
	var hostile = make_bolt(world, Vector2(200, 149), Vector2.RIGHT, false)
	hostile._physics_process(0.25)
	check(hostile.spent and player.stats.hp == 90, "enemy projectile hits player through physics query")
	var wall_bolt = make_bolt(world, Vector2(30, 149), Vector2.LEFT, true)
	wall_bolt._physics_process(0.2)
	check(wall_bolt.spent and wall_bolt.global_position.x >= 15.0, "wall stops projectile")
	var expiring = make_bolt(world, Vector2(240, 200), Vector2.RIGHT, true, 0.01)
	expiring._physics_process(0.1)
	check(expiring.spent and expiring.global_position.distance_to(Vector2(242.4, 200)) < 0.1, "lifetime clamps final travel")
	player.advance_action(3.0)
	check(player.skill_cooldowns[0] == 0.0 and player.skill_cooldowns[1] == 0.0, "both cooldowns eventually clear")
	# Kill remaining first-wave enemies, then check actual second-wave composition.
	for enemy in enemies:
		if is_instance_valid(enemy) and not enemy.is_queued_for_deletion():
			enemy.receive_hit(999, player.global_position)
	world._physics_process(2.0)
	var skeletons: Array[Node] = []
	var archers: Array[Node] = []
	var alive_count := 0
	for enemy in get_nodes_in_group(&"enemies"):
		if enemy.is_queued_for_deletion():
			continue
		enemy.set_physics_process(false)
		alive_count += 1
		if enemy.get_script() == Skeleton:
			skeletons.append(enemy)
		elif enemy.get_script() == Archer:
			archers.append(enemy)
	check(world.wave == 2 and alive_count == 4 and skeletons.size() == 1 and archers.size() == 1, "wave 2 has two slimes, skeleton and archer")
	if skeletons.size() != 1 or archers.size() != 1:
		_finish(world)
		return
	var skeleton = skeletons[0]
	var archer = archers[0]
	check(skeleton.hp == 55 and skeleton.xp_reward == 20 and skeleton.attack_damage == 14, "skeleton configured stats")
	check(archer.hp == 28 and archer.xp_reward == 16 and archer.ranged, "archer configured stats")
	player.immune_timer = 0.0
	var old_hp: int = player.stats.hp
	skeleton.global_position = player.global_position + Vector2(22, 0)
	skeleton.attack_timer = 0.0
	check(skeleton.try_begin_attack(), "skeleton melee warning begins")
	skeleton.advance_warning(0.2)
	check(player.stats.hp == old_hp, "skeleton warning has no early damage")
	skeleton.advance_warning(0.24)
	check(player.stats.hp == old_hp - 14, "skeleton melee impact")
	archer.global_position = player.global_position + Vector2(-100, 0)
	archer.attack_timer = 0.0
	check(archer.try_begin_attack() and archer.locked_direction.is_equal_approx(Vector2.RIGHT), "archer locks aim at warning start")
	player.global_position += Vector2(0, 40)
	archer.advance_warning(0.25)
	var current_bolts := get_nodes_in_group(&"projectiles").filter(func(n): return not n.is_queued_for_deletion())
	check(current_bolts.is_empty(), "archer warning spawns no early arrow")
	archer.advance_warning(0.25)
	current_bolts = get_nodes_in_group(&"projectiles").filter(func(n): return not n.is_queued_for_deletion())
	check(current_bolts.size() == 1, "archer launches one arrow")
	if current_bolts.size() == 1:
		var arrow = current_bolts[0]
		arrow.set_physics_process(false)
		check(not arrow.friendly and arrow.direction.is_equal_approx(Vector2.RIGHT), "arrow preserves locked aim after player moves")
		player.immune_timer = 0.0
		check(player.try_roll(Vector2.RIGHT), "roll accepted before arrow contact")
		old_hp = player.stats.hp
		check(not arrow.resolve_collision(player) and player.stats.hp == old_hp and arrow.spent, "arrow consumed on invulnerable player without damage")
	# Death cancels live projectiles and blocks skills.
	player.advance_action(Player.ROLL_TIME)
	player.immune_timer = 0.0
	var live = make_bolt(world, Vector2(100, 200), Vector2.RIGHT, false)
	player.receive_hit(999, Vector2.ZERO)
	check(not player.alive and live.spent and live.is_queued_for_deletion(), "death clears live projectiles")
	check(not player.try_skill(0, Vector2.RIGHT), "dead player cannot cast")
	_finish(world)

func _finish(world) -> void:
	world.queue_free()
	print("SHADOWFALL_SKILLS: ", "PASS" if failures == 0 else "FAIL", " failures=", failures, " checks=", checks)
	quit(0 if failures == 0 else 1)
