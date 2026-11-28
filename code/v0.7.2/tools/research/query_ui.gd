extends RefCounted
# Explicit research harness for the normal game's keyboard-driven UI handler.
# No transaction, item use, or movement is requested here.
const World = preload("res://scripts/world/forest.gd")
const MODES: Array[String] = ["clean", "transient", "shop_persistent", "bag_persistent", "global_persistent"]
const QUERIES: Array[String] = ["inspect_bag", "refresh_shop"]
static func press(w, action: StringName) -> bool:
	if action != &"shop" and action != &"bag":
		return false
	if Input.is_action_pressed(action):
		return false
	Input.action_press(action)
	var recognized: bool = Input.is_action_just_pressed(action)
	if recognized:
		w._handle_inventory_input()
	Input.action_release(action)
	return recognized

static func in_shop(w) -> bool:
	return w.player.inventory_open and w.panel == World.PanelMode.BUY

static func inspect_bag(w) -> bool:
	return in_shop(w) and press(w,&"shop") and w.player.inventory_open and w.panel == World.PanelMode.BAG

static func restore_shop(w) -> bool:
	return w.player.inventory_open and w.panel == World.PanelMode.BAG and press(w,&"shop") and in_shop(w)

static func refresh_shop(w) -> bool:
	return in_shop(w) and press(w,&"bag") and not w.player.inventory_open and w.try_interact() and in_shop(w)

static func persistent(mode: String, query: String) -> bool:
	return mode == "global_persistent" or (mode == "shop_persistent" and query == "refresh_shop") or (mode == "bag_persistent" and query == "inspect_bag")

static func gold(index: int) -> int:
	return 2100 + 20 * index

static func hp(index: int) -> int:
	return 30 + index
