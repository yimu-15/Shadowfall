extends Node2D
# Only used by the research runner. Covers the eligibility line, not the whole panel.
const MASK_RECT := Rect2(276,168,144,22)
const GOLD_VALUES: Array[int] = [20,40,60]
const POTION_TOTALS: Array[int] = [5,10]

static func prepare(w, gold: int, total: int, positive: bool) -> bool:
	if not GOLD_VALUES.has(gold) or not POTION_TOTALS.has(total):
		return false
	var bag = w.inventory
	if not bag.expanded or bag.slots.size() != 12 or bag.slots.count("") != 12:
		return false
	# Equal total and occupancy, differing only in hidden stack allocation.
	var full_stacks: int = 1 if total == 5 else 2
	var quantities: Array[int] = []
	if positive:
		quantities.append(2)
		quantities.append(3)
		for i in range(full_stacks-1):
			quantities.append(5)
	else:
		for i in range(full_stacks):
			quantities.append(5)
	# Assign legal inventory states before the recorded action, never during it.
	for i in range(12):
		bag.slots[i] = "rusted_blade"
	bag.potion_extra.clear()
	for i in range(quantities.size()):
		bag.slots[i] = "health_potion"
		bag.potion_extra[i] = quantities[i]-1
	bag.gold = gold
	return bag.first_empty() == -1 and bag.potion_count() == total and bag.can_accept("health_potion") == positive

func _draw() -> void:
	draw_rect(MASK_RECT,Color("121b25"))
