extends RefCounted

static func install() -> void:
	_bind_key(&"move_left", KEY_A)
	_bind_key(&"move_right", KEY_D)
	_bind_key(&"move_up", KEY_W)
	_bind_key(&"move_down", KEY_S)
	_bind_key(&"restart_run", KEY_R)
	_bind_key(&"roll", KEY_SPACE)
	_bind_key(&"skill_1", KEY_1)
	_bind_key(&"skill_2", KEY_2)
	_bind_key(&"skill_3", KEY_3)
	_bind_key(&"skill_4", KEY_4)
	_bind_key(&"skill_5", KEY_5)
	_bind_key(&"skill_6", KEY_6)
	_bind_key(&"skill_panel", KEY_K)
	_bind_key(&"interact", KEY_E)
	_bind_key(&"map_toggle", KEY_M)
	_bind_key(&"quest_log", KEY_J)
	_bind_key(&"ending_view", KEY_V)
	_bind_key(&"bag", KEY_B)
	_bind_key(&"bag_prev", KEY_UP)
	_bind_key(&"bag_next", KEY_DOWN)
	_bind_key(&"bag_prev", KEY_W)
	_bind_key(&"bag_next", KEY_S)
	_bind_key(&"shop", KEY_T)
	_bind_key(&"shop_tab", KEY_TAB)
	_bind_key(&"bag_drop", KEY_X)
	_bind_key(&"bag_sell", KEY_F)
	_bind_key(&"bag_use", KEY_ENTER)
	_bind_key(&"unequip_weapon", KEY_U)
	_bind_key(&"unequip_armor", KEY_I)
	_bind_key(&"potion", KEY_H)
	_bind_key(&"sound_mute", KEY_F6)
	_bind_key(&"sound_down", KEY_F7)
	_bind_key(&"sound_up", KEY_F8)
	if not InputMap.has_action(&"special"):
		InputMap.add_action(&"special")
		var special := InputEventMouseButton.new()
		special.button_index = MOUSE_BUTTON_RIGHT
		InputMap.action_add_event(&"special", special)
	if not InputMap.has_action(&"attack"):
		InputMap.add_action(&"attack")
		var event := InputEventMouseButton.new()
		event.button_index = MOUSE_BUTTON_LEFT
		InputMap.action_add_event(&"attack", event)

static func _bind_key(action: StringName, key: int) -> void:
	if not InputMap.has_action(action):
		InputMap.add_action(action)
	var event := InputEventKey.new()
	event.physical_keycode = key
	if not InputMap.action_has_event(action, event):
		InputMap.action_add_event(action, event)
