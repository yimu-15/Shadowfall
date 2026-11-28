extends SceneTree

const Forest = preload("res://scenes/forest.tscn")
const Navigation = preload("res://scripts/navigation/forest_navigation.gd")
const Combat = preload("res://scripts/combat/combat.gd")
const Projectile = preload("res://scripts/combat/projectile.gd")
const Elite = preload("res://scripts/enemy/elite.gd")
const Slime = preload("res://scripts/enemy/slime.gd")
const Archer = preload("res://scripts/enemy/archer.gd")
const Skeleton = preload("res://scripts/enemy/skeleton.gd")
var checks := 0
var failures := 0

func _initialize() -> void:
	call_deferred("_run")

func check(condition: bool, description: String) -> void:
	checks += 1
	if condition:
		print("PASS: ", description)
	else:
		failures += 1
		printerr("FAIL: ", description)

func active_enemies() -> Array[Node]:
	return get_nodes_in_group(&"enemies").filter(func(n): return not n.is_queued_for_deletion())

func path_safe(nav, start: Vector2, path: PackedVector2Array, goal: Vector2) -> bool:
	if path.is_empty() or not path[-1].is_equal_approx(goal):
		return false
	var previous := start
	for point in path:
		if not nav.walk_clear(previous, point):
			return false
		previous = point
	return true

func path_length(start: Vector2, path: PackedVector2Array) -> float:
	var total := 0.0
	var previous := start
	for point in path:
		total += previous.distance_to(point)
		previous = point
	return total

# Independent unweighted BFS oracle for the four-connected grid.
func bfs_steps(grid: AStarGrid2D, start: Vector2i, goal: Vector2i) -> int:
	var queue: Array[Vector2i] = [start]
	var distances := {}
	distances[start] = 0
	var cursor := 0
	while cursor < queue.size():
		var cell := queue[cursor]
		cursor += 1
		if cell == goal:
			return int(distances[cell])
		for step: Vector2i in [Vector2i.RIGHT, Vector2i.DOWN, Vector2i.LEFT, Vector2i.UP]:
			var next := cell + step
			if grid.is_in_boundsv(next) and not grid.is_point_solid(next) and not distances.has(next):
				distances[next] = int(distances[cell]) + 1
				queue.append(next)
	return -1

func _run() -> void:
	var nav = Navigation.new()
	var rectangles: Array[Rect2] = [Rect2(148, 74, 24, 48)]
	nav.configure(rectangles)
	var start := Vector2(112, 98)
	var goal := Vector2(204, 98)
	check(nav.grid.region.size == Vector2i(60, 34), "grid dimensions")
	check(nav.grid.diagonal_mode == AStarGrid2D.DIAGONAL_MODE_NEVER, "four-connected A star grid")
	check(nav.grid.default_estimate_heuristic == AStarGrid2D.HEURISTIC_MANHATTAN, "Manhattan heuristic")
	check(nav.grid.is_point_solid(Vector2i(19, 12)), "obstacle cell blocked")
	check(nav.grid.is_point_solid(Vector2i(0, 0)), "outside arena blocked")
	check(not nav.center_clear(Vector2(143, 98)), "body clearance blocks near-wall center")
	check(nav.center_clear(start) and nav.center_clear(goal), "valid endpoint clearance")
	check(not nav.line_clear(start, goal), "obstacle blocks center ray")
	check(nav.line_clear(Vector2(112, 70), Vector2(204, 70)) and not nav.walk_clear(Vector2(112, 70), Vector2(204, 70)), "ray clearance differs from body clearance")
	var before: int = nav.search_count
	var direct: PackedVector2Array = nav.find_path(Vector2(200, 149), Vector2(280, 149))
	check(direct.size() == 1 and nav.search_count == before, "direct route avoids A star query")
	var detour: PackedVector2Array = nav.find_path(start, goal)
	check(detour.size() > 1 and nav.search_count == before + 1, "blocked route invokes A star")
	check(path_safe(nav, start, detour, goal), "every route segment respects swept body")
	check(path_length(start, detour) > start.distance_to(goal), "detour longer than blocked straight line")
	var a_cell: Vector2i = nav.anchor(start)
	var b_cell: Vector2i = nav.anchor(goal)
	var grid_path: Array[Vector2i] = nav.grid.get_id_path(a_cell, b_cell)
	check(not grid_path.is_empty() and grid_path.size() - 1 == bfs_steps(nav.grid, a_cell, b_cell), "A star grid steps match independent BFS oracle")
	check(detour == nav.find_path(start, goal), "same grid and endpoints reproduce route")
	check(nav.find_path(start, Vector2(160, 98)).is_empty(), "invalid goal returns empty path")
	var disconnected = Navigation.new()
	var barrier: Array[Rect2] = [Rect2(148, 50, 24, 196)]
	disconnected.configure(barrier)
	check(disconnected.find_path(start, goal).is_empty(), "disconnected grid returns no route")
	# Local timings only: fixed query corpus, no frame-rate or threshold claims.
	var timings: Array[float] = []
	var valid_queries := 0
	for i in range(200):
		var a := start + Vector2(0, i % 5 - 2)
		var b := goal + Vector2(0, i % 7 - 3)
		var tick := Time.get_ticks_usec()
		var route: PackedVector2Array = nav.find_path(a, b)
		timings.append(float(Time.get_ticks_usec() - tick) / 1000.0)
		if path_safe(nav, a, route, b):
			valid_queries += 1
	timings.sort()
	check(valid_queries == 200, "all 200 benchmark paths valid")
	print("NAV_BENCH queries=200 valid=", valid_queries, " p50_ms=", timings[99], " p95_ms=", timings[189], " mean_ms=", timings.reduce(func(acc, value): return acc + value, 0.0) / timings.size())
	var world = Forest.instantiate()
	root.add_child(world)
	world.smoke_mode = true
	world.set_physics_process(false)
	var player = world.player
	player.set_physics_process(false)
	var enemies := active_enemies()
	check(enemies.size() == 4 and world.get_node("Walls").get_child_count() == 7, "initial wave and seven wall bodies")
	if enemies.size() != 4:
		_finish(world)
		return
	for enemy in enemies:
		enemy.set_physics_process(false)
		enemy.global_position = Vector2(390, 90)
	player.global_position = start
	await physics_frame
	await physics_frame
	var collision = player.move_and_collide(Vector2(100, 0))
	check(collision != null and player.global_position.x < 148.0, "actual player collision against interior obstacle")
	# Positions on either side of the thicket, with valid body clearance.
	player.global_position = Vector2(139, 98)
	var first = enemies[0]
	first.global_position = Vector2(181, 98)
	var hp_before: int = first.hp
	check(Combat.radial_strike(self, player.global_position, 48.0, 18) == 0 and first.hp == hp_before, "nova cannot damage through solid obstacle")
	var bolt = Projectile.new()
	bolt.configure(start, Vector2.RIGHT, 240.0, 21, 1.0, true)
	world.actors.add_child(bolt)
	bolt.set_physics_process(false)
	await physics_frame
	await physics_frame
	bolt._physics_process(0.4)
	check(bolt.spent and absf(bolt.global_position.x - 148.0) < 0.5 and first.hp == hp_before, "actual projectile collides with obstacle before target")
	# Run an actual enemy pursuit on physics ticks; no teleporting across wall.
	first.global_position = start
	player.global_position = goal
	first.alerted = true
	first.attack_timer = 999.0
	first.set_physics_process(true)
	var invalid_frames := 0
	var reached := false
	for i in range(360):
		await physics_frame
		if not world.navigation.center_clear(first.global_position):
			invalid_frames += 1
		if first.global_position.distance_to(goal) <= first.attack_distance + 1.0 and first.has_clear_line(goal):
			reached = true
			break
	first.set_physics_process(false)
	check(reached, "live slime navigates around obstacle to attack range")
	check(invalid_frames == 0, "live slime never enters solid clearance")
	# First and second waves remain compatible; third introduces the elite.
	for enemy in enemies:
		enemy.receive_hit(999, player.global_position)
	world._physics_process(2.0)
	var wave_two := active_enemies()
	check(world.wave == 2 and wave_two.size() == 4, "wave two preserves four enemies")
	var archer = null
	for enemy in wave_two:
		enemy.set_physics_process(false)
		if enemy.get_script() == Archer:
			archer = enemy
	check(archer != null, "wave two archer exists")
	if archer != null:
		archer.global_position = start
		player.global_position = goal
		archer.attack_timer = 0.0
		check(not archer.try_begin_attack() and archer.warning_timer == 0.0, "archer rejects aim through obstacle")
		archer.alerted = true
		var v: Vector2 = archer.chase_velocity(goal, 1.0 / 60.0)
		check(v.length() > 0.0 and archer.route.size() > 1, "blocked archer requests route")
		var searches: int = world.navigation.search_count
		archer.chase_velocity(goal, 1.0 / 60.0)
		check(world.navigation.search_count == searches, "route cache avoids immediate repeat query")
		archer.chase_velocity(goal + Vector2(16, 0), 1.0 / 60.0)
		check(world.navigation.search_count == searches + 1, "moving target triggers replanning")
		archer.global_position = Vector2(240, 149)
		player.global_position = Vector2(280, 149)
		check(archer.try_begin_attack(), "archer can aim along clear line")
	for enemy in wave_two:
		enemy.receive_hit(999, player.global_position)
	world._physics_process(2.0)
	var wave_three := active_enemies()
	var counts := {"slime": 0, "skeleton": 0, "archer": 0, "elite": 0}
	var elite = null
	var spawn_clear := true
	for enemy in wave_three:
		enemy.set_physics_process(false)
		if not world.navigation.center_clear(enemy.global_position, 10.0):
			spawn_clear = false
		if enemy.get_script() == Elite:
			elite = enemy
			counts["elite"] += 1
		elif enemy.get_script() == Slime:
			counts["slime"] += 1
		elif enemy.get_script() == Skeleton:
			counts["skeleton"] += 1
		elif enemy.get_script() == Archer:
			counts["archer"] += 1
	check(world.wave == 3 and wave_three.size() == 4 and counts.values() == [1, 1, 1, 1], "third wave contains one of each enemy type")
	check(spawn_clear, "all third-wave spawns have valid clearance")
	if elite == null:
		_finish(world)
		return
	check(elite.base_hp == 90 and elite.hp == 117 and elite.max_hp == 117 and elite.xp_reward == 36, "elite base stats and third-wave scaled HP")
	player.global_position = Vector2(240, 149)
	elite.global_position = Vector2(262, 149)
	elite.attack_timer = 0.0
	player.immune_timer = 0.0
	var hp: int = player.stats.hp
	check(elite.try_begin_attack() and not elite.heavy and is_equal_approx(elite.windup_time, 0.48), "elite standard warning")
	elite.advance_warning(0.24)
	check(player.stats.hp == hp, "elite warning does not deal early damage")
	elite.advance_warning(0.24)
	check(player.stats.hp == hp - 16, "elite standard impact")
	elite.attack_timer = 0.0
	player.immune_timer = 0.0
	hp = player.stats.hp
	check(elite.try_begin_attack() and elite.heavy and is_equal_approx(elite.impact_distance, 46.0), "elite alternates to heavy warning")
	player.global_position = Vector2(222, 149)
	elite.advance_warning(0.72)
	check(player.stats.hp == hp - 24, "elite heavy reaches beyond normal impact radius")
	player.global_position = Vector2(240, 149)
	elite.attack_timer = 0.0
	check(elite.try_begin_attack() and not elite.heavy, "elite returns to standard pattern")
	elite.receive_hit(1, player.global_position)
	check(elite.warning_timer == 0.0, "elite warning interrupted by hit")
	# Isolate the death reward and retain prior loot semantics.
	var old_kills: int = world.kills
	var old_loot: int = world.loot_root.get_child_count()
	elite.receive_hit(999, player.global_position)
	check(world.kills == old_kills + 1 and world.loot_root.get_child_count() == old_loot + 1, "elite grants one kill and loot bundle")
	_finish(world)

func _finish(world) -> void:
	world.queue_free()
	print("SHADOWFALL_NAVIGATION: ", "PASS" if failures == 0 else "FAIL", " failures=", failures, " checks=", checks)
	quit(0 if failures == 0 else 1)
