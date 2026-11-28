extends RefCounted

# Distinct normal attack profiles; skill scaling remains independent.
static func reach(id: String) -> float:
	match id:
		"iron_greatsword": return 55.0
		"ember_staff": return 108.0
		"dusk_twins": return 32.0
	return 39.0

static func half_angle(id: String) -> float:
	match id:
		"iron_greatsword": return 1.35
		"ember_staff": return 0.15
		"dusk_twins": return 1.05
	return 0.95

static func windup(id: String) -> float:
	match id:
		"iron_greatsword": return 0.25
		"ember_staff": return 0.18
		"dusk_twins": return 0.06
	return 0.10

static func recovery(id: String) -> float:
	match id:
		"iron_greatsword": return 0.43
		"ember_staff": return 0.36
		"dusk_twins": return 0.16
	return 0.26

static func single_target(id: String) -> bool:
	return id == "ember_staff"
