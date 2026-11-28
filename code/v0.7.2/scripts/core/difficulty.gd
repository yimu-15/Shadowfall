extends RefCounted
# Only incoming damage changes; Normal retains the accepted combat balance.
const IDS := ["easy","normal","hard"]
const LABELS := ["简单","普通","困难"]
const MULTIPLIERS := [0.7,1.0,1.3]

static func valid(value) -> bool:
	return value is String and value in IDS

static func label(value: String) -> String:
	var i := IDS.find(value)
	return LABELS[i] if i >= 0 else LABELS[1]

static func incoming(amount: int, id: String) -> int:
	if amount <= 0: return 0
	var i := IDS.find(id)
	return maxi(1,roundi(float(amount)*float(MULTIPLIERS[i if i>=0 else 1])))
