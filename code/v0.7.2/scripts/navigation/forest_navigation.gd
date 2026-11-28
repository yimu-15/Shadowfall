extends RefCounted

# Static map navigation. The grid and visibility checks share the same rectangles
# used to create collision bodies. Actors are circles of radius 8 px.
const CELL := 8
const CLEARANCE := 9.0
const BODY_RADIUS := 8.0
const REGION := Rect2i(0, 0, 60, 34)
const WALKABLE := Rect2(16, 50, 448, 196)
var walkable := WALKABLE
var grid := AStarGrid2D.new()
var obstacles: Array[Rect2] = []
var search_count := 0

func configure(rectangles: Array[Rect2], bounds: Rect2 = WALKABLE, region: Rect2i = REGION) -> void:
	walkable = bounds
	obstacles = rectangles.duplicate()
	grid.region = region
	grid.cell_size = Vector2(CELL, CELL)
	grid.offset = Vector2(CELL * 0.5, CELL * 0.5)
	grid.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_NEVER
	grid.default_compute_heuristic = AStarGrid2D.HEURISTIC_MANHATTAN
	grid.default_estimate_heuristic = AStarGrid2D.HEURISTIC_MANHATTAN
	grid.update()
	for y in range(region.position.y, region.end.y):
		for x in range(region.position.x, region.end.x):
			var cell := Vector2i(x, y)
			var point := grid.get_point_position(cell)
			var blocked := not walkable.grow(-CLEARANCE).has_point(point)
			for obstacle in obstacles:
				if obstacle.grow(CLEARANCE).has_point(point):
					blocked = true
			grid.set_point_solid(cell, blocked)
	search_count = 0

func center_clear(point: Vector2, padding: float = BODY_RADIUS) -> bool:
	var bounds := walkable.grow(-padding)
	if point.x < bounds.position.x or point.y < bounds.position.y or point.x > bounds.end.x or point.y > bounds.end.y:
		return false
	for obstacle in obstacles:
		var nearest := point.clamp(obstacle.position, obstacle.end)
		if nearest.distance_squared_to(point) <= padding * padding:
			return false
	return true

# Slab intersection: inclusive boundaries block tangent paths as well.
static func segment_hits_rect(a: Vector2, b: Vector2, rect: Rect2) -> bool:
	var direction := b - a
	var lo := 0.0
	var hi := 1.0
	for axis in range(2):
		if absf(direction[axis]) < 0.000001:
			if a[axis] < rect.position[axis] or a[axis] > rect.end[axis]:
				return false
		else:
			var t1: float = (rect.position[axis] - a[axis]) / direction[axis]
			var t2: float = (rect.end[axis] - a[axis]) / direction[axis]
			lo = maxf(lo, minf(t1, t2))
			hi = minf(hi, maxf(t1, t2))
			if lo > hi:
				return false
	return true

func line_clear(a: Vector2, b: Vector2, padding: float = 0.0) -> bool:
	for obstacle in obstacles:
		if segment_hits_rect(a, b, obstacle):
			return false
		if padding <= 0.0:
			continue
		# Rounded Minkowski sum: two strips and four corner circles.
		var horizontal := Rect2(obstacle.position - Vector2(padding, 0), obstacle.size + Vector2(2 * padding, 0))
		var vertical := Rect2(obstacle.position - Vector2(0, padding), obstacle.size + Vector2(0, 2 * padding))
		if segment_hits_rect(a, b, horizontal) or segment_hits_rect(a, b, vertical):
			return false
		for corner: Vector2 in [obstacle.position, obstacle.end, Vector2(obstacle.position.x, obstacle.end.y), Vector2(obstacle.end.x, obstacle.position.y)]:
			var segment := b - a
			var fraction := 0.0 if segment.length_squared() < 0.000001 else clampf((corner - a).dot(segment) / segment.length_squared(), 0.0, 1.0)
			if corner.distance_squared_to(a + segment * fraction) <= padding * padding:
				return false
	return true

func walk_clear(a: Vector2, b: Vector2) -> bool:
	# Bounds are convex, so valid endpoints imply an in-bounds segment.
	return center_clear(a) and center_clear(b) and line_clear(a, b, BODY_RADIUS)

func anchor(point: Vector2) -> Vector2i:
	var cell := Vector2i(floori(point.x / CELL), floori(point.y / CELL))
	var best := Vector2i(-1, -1)
	var best_distance := INF
	# Only connect to a nearby grid point with an unobstructed approach.
	for y in range(cell.y - 3, cell.y + 4):
		for x in range(cell.x - 3, cell.x + 4):
			var candidate := Vector2i(x, y)
			if not grid.is_in_boundsv(candidate) or grid.is_point_solid(candidate):
				continue
			var pos := grid.get_point_position(candidate)
			var distance := point.distance_squared_to(pos)
			if distance < best_distance and walk_clear(point, pos):
				best_distance = distance
				best = candidate
	return best

func find_path(start: Vector2, goal: Vector2) -> PackedVector2Array:
	if walk_clear(start, goal):
		return PackedVector2Array([goal])
	var a := anchor(start)
	var b := anchor(goal)
	if a.x < 0 or b.x < 0:
		return PackedVector2Array()
	search_count += 1
	var raw := grid.get_point_path(a, b)
	if raw.is_empty():
		return PackedVector2Array()
	# Guard each segment against the exact geometry (not only grid centers).
	var result := PackedVector2Array()
	var previous := start
	for point in raw:
		if not walk_clear(previous, point):
			return PackedVector2Array()
		if not previous.is_equal_approx(point):
			result.append(point)
		previous = point
	if not walk_clear(previous, goal):
		return PackedVector2Array()
	result.append(goal)
	return result
