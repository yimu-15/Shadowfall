extends RefCounted
const Eq = preload("res://tools/research/equivalence_fixture.gd")
const Modes = preload("res://tools/research/fault_layer.gd")
const COMPOSITE: String = "masked_replay"
static func gold(index: int) -> int:
	return 100 + 20 * index
static func hp(index: int) -> int:
	return 25 + index if index < 75 else 10 + index - 75
static func indices(profile: String) -> Array[int]:
	var result: Array[int] = []
	if profile == "formal":
		for i in range(75):
			result.append(i)
	elif profile == "smoke":
		for i in range(75,90):
			result.append(i)
	return result
static func setup(w, index: int, total: int, positive: bool) -> bool:
	if index < 0 or index >= 90 or not Eq.POTION_TOTALS.has(total):
		return false
	if not Eq.prepare(w,40,total,positive):
		return false
	w.inventory.gold = gold(index)
	w.player.stats.hp = hp(index)
	return w.inventory.can_accept("health_potion") == positive
