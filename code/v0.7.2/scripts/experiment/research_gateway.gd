extends Node

# Separate event channels. No disk output or fault injection in v0.1.x.
# Never forward truth_record to inference consumers.
signal observation_event(record: Dictionary)
signal truth_record(record: Dictionary)
var enabled := false
var seed_value := 1729
var action_counter := 0

func begin_action(action_type: String, public_payload: Dictionary = {}) -> int:
	action_counter += 1
	if enabled:
		observation_event.emit({"action_id": action_counter, "action_type": action_type,
			"tick": Engine.get_physics_frames(), "timestamp_ms": Time.get_ticks_msec(),
			"payload": public_payload.duplicate(true)})
	return action_counter

func record_truth(action_id: int, outcome: bool, snapshot: Dictionary) -> void:
	if enabled:
		truth_record.emit({"action_id": action_id, "true_outcome": outcome,
			"tick": Engine.get_physics_frames(), "timestamp_ms": Time.get_ticks_msec(),
			"state": snapshot.duplicate(true)})
