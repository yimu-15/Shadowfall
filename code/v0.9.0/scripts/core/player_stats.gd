extends RefCounted

signal changed
signal leveled(new_level: int)

var level: int = 1
var hp: int = 100
var max_hp: int = 100
var exp: int = 0
var damage: int = 12 # Base damage; level progression remains independent of gear.
var equipment_attack: int = 0
var defense: int = 0
var max_stamina: float = 100.0
var stamina: float = 100.0

var max_mp: float = 60.0
var mp: float = 60.0

func spend_mp(amount: float) -> bool:
	if amount <= 0.0 or mp < amount:
		return false
	mp -= amount
	return true

func restore_mp(amount: float) -> void:
	mp = minf(max_mp, mp + maxf(0.0, amount))

func spend_stamina(amount: float) -> bool:
	if amount <= 0.0 or stamina < amount:
		return false
	stamina -= amount
	return true

func restore_stamina(amount: float) -> void:
	stamina = minf(max_stamina, stamina + maxf(0.0, amount))

func required_exp() -> int:
	return 36 + (level - 1) * 12

func grant_exp(amount: int) -> void:
	if amount <= 0 or hp <= 0:
		return
	exp += amount
	while exp >= required_exp():
		exp -= required_exp()
		level += 1
		max_hp += 15
		damage += 3
		hp = max_hp
		leveled.emit(level)
	changed.emit()

func effective_damage() -> int:
	return damage + equipment_attack

func heal(amount: int) -> int:
	if hp <= 0 or amount <= 0:
		return 0
	var applied := mini(max_hp - hp, amount)
	hp += applied
	if applied > 0:
		changed.emit()
	return applied

func take_damage(amount: int) -> int:
	var applied := mini(hp, maxi(1, amount - defense)) if amount > 0 else 0
	hp -= applied
	if applied > 0:
		changed.emit()
	return applied

func snapshot() -> Dictionary:
	return {"player_hp": hp, "player_max_hp": max_hp, "player_level": level,
		"exp": exp, "exp_required": required_exp(), "attack_damage": effective_damage(), "base_attack": damage, "defense": defense,
		"stamina": stamina, "max_stamina": max_stamina, "mp": mp, "max_mp": max_mp}
