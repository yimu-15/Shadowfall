extends RefCounted

# Stable IDs are for state/serialization; display names are presentation only.
const ITEMS := {
	"rusted_blade": {"name": "Rusted Blade", "kind": "weapon", "quality": "common", "bonus": 3},
	"moonsteel_blade": {"name": "Moonsteel Blade", "kind": "weapon", "quality": "rare", "bonus": 6},
	"shadowfang": {"name": "Shadowfang", "kind": "weapon", "quality": "epic", "bonus": 10},
	"leather_armor": {"name": "Leather Armor", "kind": "armor", "quality": "common", "bonus": 2},
	"warden_armor": {"name": "Warden Armor", "kind": "armor", "quality": "rare", "bonus": 4},
	"nightguard": {"name": "Nightguard", "kind": "armor", "quality": "epic", "bonus": 6},
	"sunforged_blade": {"name": "Sunforged Blade", "kind": "weapon", "quality": "legendary", "bonus": 16},
	"dawnplate": {"name": "Dawnplate", "kind": "armor", "quality": "legendary", "bonus": 9},
	"iron_greatsword": {"name": "Iron Greatsword", "kind": "weapon", "quality": "rare", "bonus": 9},
	"ember_staff": {"name": "Ember Staff", "kind": "weapon", "quality": "epic", "bonus": 12},
	"dusk_twins": {"name": "Dusk Twins", "kind": "weapon", "quality": "legendary", "bonus": 14},
	"health_potion": {"name": "Health Potion", "kind": "potion", "quality": "common", "bonus": 35}
}

static func valid(id: String) -> bool:
	return ITEMS.has(id)

static func info(id: String) -> Dictionary:
	return ITEMS.get(id, {}).duplicate(true)

static func item_name(id: String) -> String:
	return str(ITEMS.get(id, {}).get("name", "Empty"))

static func kind(id: String) -> String:
	return str(ITEMS.get(id, {}).get("kind", ""))

static func bonus(id: String) -> int:
	return int(ITEMS.get(id, {}).get("bonus", 0))

static func color(id: String) -> Color:
	match ITEMS.get(id, {}).get("quality", ""):
		"legendary": return Color("ffd36b")
		"rare": return Color("83c3ff")
		"epic": return Color("d29cff")
	return Color("e0dfce")

# First three kills introduce each item category. Later drops use only loot RNG.
static func roll_drop(kill_index: int, rng: RandomNumberGenerator, expanded: bool = false) -> Dictionary:
	var gold := rng.randi_range(4, 8)
	var id := ""
	match kill_index:
		1: id = "rusted_blade"
		2: id = "leather_armor"
		3: id = "health_potion"
		_:
			var roll := rng.randi_range(0, 99)
			if roll < 25: id = "health_potion"
			elif roll < 42: id = "rusted_blade"
			elif roll < 59: id = "leather_armor"
			elif roll < 67: id = "moonsteel_blade"
			elif roll < 75: id = "warden_armor"
			elif roll < 78: id = "shadowfang"
			elif roll < 81: id = "nightguard"
			elif roll < 82: id = "sunforged_blade"
			elif roll < 83: id = "dawnplate"
			elif expanded and roll < 88: id = "iron_greatsword"
			elif expanded and roll < 91: id = "ember_staff"
			elif expanded and roll < 92: id = "dusk_twins"
	return {"gold": gold, "item_id": id}
