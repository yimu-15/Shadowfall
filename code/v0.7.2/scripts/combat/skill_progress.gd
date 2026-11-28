extends RefCounted

const MAX_RANK := 3
const UNLOCK_PRICE := 80
const NAMES := ["寒霜新星", "奥术飞弹", "雷霆震击", "烈焰爆发", "生命汲取", "裂空剑气"]
const BASE_RANGE := [48.0, 240.0, 68.0, 82.0, 54.0, 310.0]
const BASE_MULT := [1.5, 1.75, 2.2, 2.5, 1.35, 2.0]
const EXTRA_PRICES := [100, 120, 130]
var unlocked: Array[bool] = [true, true, false]
var damage_rank: Array[int] = [0, 0, 0]
var range_rank: Array[int] = [0, 0, 0]

func enable_expanded() -> void:
	while unlocked.size() < 6:
		unlocked.append(false)
		damage_rank.append(0)
		range_rank.append(0)

func can_cast(slot: int) -> bool:
	return slot >= 0 and slot < unlocked.size() and unlocked[slot]

func power(slot: int, attack: int) -> int:
	return roundi(attack * BASE_MULT[slot] * (1.0 + 0.20 * damage_rank[slot]))

func reach(slot: int) -> float:
	return BASE_RANGE[slot] * (1.0 + 0.15 * range_rank[slot])

# Preserve old row IDs. Additional skills have unlock, damage, range rows.
func row_count() -> int:
	return 7 + (unlocked.size() - 3) * 3

func row_slot(row: int) -> int:
	if row < 0 or row >= row_count():
		return -1
	if row == 0:
		return 2
	if row < 7:
		return floori(float(row - 1) / 2.0)
	return 3 + floori(float(row - 7) / 3.0)

# 0 unlock, 1 damage, 2 range.
func row_operation(row: int) -> int:
	if row == 0:
		return 0
	if row < 7:
		return 1 if row % 2 == 1 else 2
	return (row - 7) % 3

func price(row: int) -> int:
	var slot := row_slot(row)
	if slot < 0:
		return 0
	var operation := row_operation(row)
	if operation == 0:
		return 0 if unlocked[slot] else (UNLOCK_PRICE if slot == 2 else int(EXTRA_PRICES[slot - 3]))
	var rank: int = damage_rank[slot] if operation == 1 else range_rank[slot]
	if not unlocked[slot] or rank >= MAX_RANK:
		return 0
	return 30 + 20 * rank

func purchase(row: int, bag) -> bool:
	var cost := price(row)
	if cost <= 0 or bag.gold < cost:
		return false
	var slot := row_slot(row)
	var operation := row_operation(row)
	bag.gold -= cost
	match operation:
		0: unlocked[slot] = true
		1: damage_rank[slot] += 1
		2: range_rank[slot] += 1
	return true

func row_label(row: int) -> String:
	var slot := row_slot(row)
	if slot < 0:
		return "无效"
	var operation := row_operation(row)
	if operation == 0:
		return NAMES[slot] + "已解锁" if unlocked[slot] else "解锁" + NAMES[slot]
	var rank: int = damage_rank[slot] if operation == 1 else range_rank[slot]
	return "%s %s %d/%d" % [NAMES[slot], "伤害" if operation == 1 else "范围", rank, MAX_RANK]

func snapshot() -> Dictionary:
	return {"skill_unlocked": unlocked.duplicate(), "skill_damage_rank": damage_rank.duplicate(), "skill_range_rank": range_rank.duplicate()}
