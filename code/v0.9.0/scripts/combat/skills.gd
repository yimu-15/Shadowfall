extends RefCounted

const MP_REGEN := 5.0
const RECOVERY := 0.30
const NOVA_RADIUS := 48.0
const FLASH_TIME := 0.25

static func cost(slot: int) -> float:
	return [18.0, 12.0, 24.0, 28.0, 20.0, 22.0][slot]

static func cooldown(slot: int) -> float:
	return [2.4, 1.2, 3.5, 4.2, 3.0, 2.0][slot]
