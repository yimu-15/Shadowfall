extends RefCounted
# Capture only the deliberately narrow allowlist for this infrastructure pilot.
var requests: Array[Dictionary] = []
var truths: Array[Dictionary] = []

func on_request(record: Dictionary) -> void:
	requests.append(record.duplicate(true))

func on_truth(record: Dictionary) -> void:
	truths.append(record.duplicate(true))

static func public_action(record: Dictionary) -> Dictionary:
	var kind: String = str(record.get("action_type", ""))
	var payload: Dictionary = record.get("payload", {})
	match kind:
		"buy":
			if payload.has("shop_row") and typeof(payload["shop_row"]) == TYPE_INT:
				return {"type":kind,"payload":{"shop_row":payload["shop_row"]}}
		"equip":
			if payload.has("slot") and typeof(payload["slot"]) == TYPE_INT:
				return {"type":kind,"payload":{"slot":payload["slot"]}}
		"attack":
			if payload.has("aim_x") and payload.has("aim_y"):
				var x = payload["aim_x"]
				var y = payload["aim_y"]
				if (typeof(x)==TYPE_FLOAT or typeof(x)==TYPE_INT) and (typeof(y)==TYPE_FLOAT or typeof(y)==TYPE_INT) and is_finite(float(x)) and is_finite(float(y)):
					return {"type":kind,"payload":{"aim_x":x,"aim_y":y}}
	return {}

func valid() -> bool:
	if requests.size()!=1 or truths.size()!=1:
		return false
	var a: Dictionary = requests[0]
	var b: Dictionary = truths[0]
	return a.has("action_id") and b.has("action_id") and a["action_id"]==b["action_id"] and typeof(b.get("true_outcome"))==TYPE_BOOL and typeof(b.get("state"))==TYPE_DICTIONARY and not public_action(a).is_empty()

static func rgb_hash(image: Image) -> String:
	var ctx: HashingContext = HashingContext.new()
	ctx.start(HashingContext.HASH_SHA256)
	ctx.update(image.get_data())
	return ctx.finish().hex_encode()
