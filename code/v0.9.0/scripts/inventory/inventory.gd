extends RefCounted

const Catalog = preload("res://scripts/inventory/item_catalog.gd")
const CAPACITY := 8
var slots: Array[String] = ["", "", "", "", "", "", "", ""]
var expanded := false
var potion_extra: Dictionary = {}
var gold: int = 0

func enable_expanded() -> void:
	expanded = true
	while slots.size() < 12:
		slots.append("")

func quantity(index: int) -> int:
	if not valid_slot(index) or slots[index].is_empty():
		return 0
	return 1 + int(potion_extra.get(index, 0)) if slots[index] == "health_potion" else 1

func destination(item_id: String) -> int:
	if expanded and item_id == "health_potion":
		for i in range(slots.size()):
			if slots[i] == item_id and quantity(i) < 5:
				return i
	return first_empty()

func can_accept(item_id: String) -> bool:
	return Catalog.valid(item_id) and destination(item_id) >= 0

func remove_one(index: int) -> bool:
	if not valid_slot(index) or slots[index].is_empty():
		return false
	if quantity(index) > 1:
		potion_extra[index] = quantity(index) - 2
	else:
		potion_extra.erase(index)
		slots[index] = ""
	return true

var weapon: String = ""
var armor: String = ""

func valid_slot(index: int) -> bool:
	return index >= 0 and index < slots.size()

func first_empty() -> int:
	return slots.find("")

func accept_loot(item_id: String, amount: int) -> bool:
	# Validate both parts before mutating: no partial pickup, no duplicate gold.
	if amount < 0 or (item_id.is_empty() and amount == 0):
		return false
	if not item_id.is_empty():
		if not can_accept(item_id):
			return false
		var index := destination(item_id)
		if slots[index] == "health_potion" and item_id == "health_potion":
			potion_extra[index] = quantity(index)
		else:
			potion_extra.erase(index)
			slots[index] = item_id
	gold += amount
	return true

func equip(index: int) -> bool:
	if not valid_slot(index):
		return false
	var id := slots[index]
	match Catalog.kind(id):
		"weapon":
			slots[index] = weapon
			weapon = id
		"armor":
			slots[index] = armor
			armor = id
		_:
			return false
	return true

func unequip(kind: String) -> bool:
	var index := first_empty()
	if index == -1:
		return false
	if kind == "weapon" and not weapon.is_empty():
		slots[index] = weapon
		weapon = ""
	elif kind == "armor" and not armor.is_empty():
		slots[index] = armor
		armor = ""
	else:
		return false
	return true

func potion_slot() -> int:
	return slots.find("health_potion")

func potion_count() -> int:
	var total := 0
	for i in range(slots.size()):
		if slots[i] == "health_potion":
			total += quantity(i)
	return total

func use_potion(index: int, stats) -> bool:
	if not valid_slot(index) or slots[index] != "health_potion" or stats.hp <= 0 or stats.hp >= stats.max_hp:
		return false
	var amount := Catalog.bonus(slots[index])
	remove_one(index)
	stats.heal(amount)
	return true

func snapshot() -> Dictionary:
	var quantities: Array[int] = []
	for i in range(slots.size()):
		quantities.append(quantity(i))
	return {"inventory_quantities": quantities, "inventory_items": slots.duplicate(), "gold": gold, "equipped_weapon": weapon,
		"equipped_armor": armor, "potion_count": potion_count()}
