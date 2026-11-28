extends RefCounted

const Catalog = preload("res://scripts/inventory/item_catalog.gd")
# Stable row order and authoritative prices; the UI never submits a price.
const STOCK: Array[String] = ["health_potion", "rusted_blade", "leather_armor", "moonsteel_blade", "warden_armor", "shadowfang", "nightguard", "sunforged_blade", "dawnplate"]
const EXTRA_STOCK: Array[String] = ["iron_greatsword", "ember_staff", "dusk_twins"]
const PRICES := {"health_potion": 10, "rusted_blade": 16, "leather_armor": 16, "moonsteel_blade": 36, "warden_armor": 36, "shadowfang": 70, "nightguard": 70, "sunforged_blade": 140, "dawnplate": 140, "iron_greatsword": 48, "ember_staff": 90, "dusk_twins": 155}

static func count(expanded: bool = false) -> int:
	return STOCK.size() + (EXTRA_STOCK.size() if expanded else 0)

static func item_at(row: int, expanded: bool = false) -> String:
	if row < 0 or row >= count(expanded):
		return ""
	return STOCK[row] if row < STOCK.size() else EXTRA_STOCK[row - STOCK.size()]

static func buy_price(id: String) -> int:
	return int(PRICES.get(id, 0))

static func sell_price(id: String) -> int:
	return floori(buy_price(id) * 0.5)

static func buy(bag, row: int) -> bool:
	var id := item_at(row, bag.expanded)
	var cost := buy_price(id)
	if cost <= 0 or bag.gold < cost or not bag.accept_loot(id, 0):
		return false
	bag.gold -= cost
	return true

static func sell(bag, slot: int) -> bool:
	if not bag.valid_slot(slot):
		return false
	var id: String = bag.slots[slot]
	var value := sell_price(id)
	if not Catalog.valid(id) or value <= 0:
		return false
	bag.remove_one(slot)
	bag.gold += value
	return true
