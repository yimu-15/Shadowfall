extends SceneTree

const WorldScript = preload("res://scripts/world/forest.gd")
const Forest = preload("res://scenes/forest.tscn")
const Shop = preload("res://scripts/inventory/shop.gd")
const Inventory = preload("res://scripts/inventory/inventory.gd")
const InputSetup = preload("res://scripts/core/input_setup.gd")
const Player = preload("res://scripts/player/player.gd")
const Zh = preload("res://scripts/ui/zh_cn.gd")
var checks := 0
var failures := 0
var observed: Array[Dictionary] = []
var truths: Array[Dictionary] = []

func _initialize() -> void:
	call_deferred("_run")

func check(ok: bool, description: String) -> void:
	checks += 1
	if ok:
		print("PASS: ", description)
	else:
		failures += 1
		printerr("FAIL: ", description)

func has_key(action: StringName, key: int) -> bool:
	for event in InputMap.action_get_events(action):
		if event is InputEventKey and event.physical_keycode == key:
			return true
	return false

func _run() -> void:
	InputSetup.install()
	InputSetup.install()
	check(has_key(&"bag_prev", KEY_W) and has_key(&"bag_prev", KEY_UP), "W and Up both select previous")
	check(has_key(&"bag_next", KEY_S) and has_key(&"bag_next", KEY_DOWN), "S and Down both select next")
	check(InputMap.action_get_events(&"bag_prev").size() == 2 and InputMap.action_get_events(&"bag_next").size() == 2, "input setup idempotent")
	check(has_key(&"move_up", KEY_W) and has_key(&"move_down", KEY_S), "movement bindings preserved")
	check(has_key(&"shop", KEY_T) and has_key(&"shop_tab", KEY_TAB) and has_key(&"bag_sell", KEY_F) and has_key(&"bag_drop", KEY_X), "shop shortcuts installed")
	var bag = Inventory.new()
	check(Shop.STOCK.size() == 9 and Shop.item_at(-1) == "" and Shop.item_at(9) == "" and Shop.item_at(7) == "sunforged_blade" and Shop.item_at(8) == "dawnplate", "nine item stock and row bounds")
	var fair := true
	for item_id in Shop.STOCK:
		fair = fair and Shop.buy_price(item_id) > Shop.sell_price(item_id) and Shop.sell_price(item_id) > 0
	check(fair, "all resale prices below purchase price")
	check(Shop.buy_price("unknown") == 0 and Shop.sell_price("unknown") == 0, "unknown prices rejected")
	var before: Dictionary = bag.snapshot()
	check(not Shop.buy(bag, 1) and bag.snapshot() == before, "insufficient gold leaves state unchanged")
	bag.gold = 16
	check(Shop.buy(bag, 1) and bag.gold == 0 and bag.slots[0] == "rusted_blade", "exact balance purchase commits")
	check(Shop.sell(bag, 0) and bag.gold == 8 and bag.slots[0] == "", "sale credits half price and removes item")
	check(not Shop.sell(bag, 0) and bag.gold == 8, "same empty slot cannot sell twice")
	before = bag.snapshot()
	check(not Shop.buy(bag, -1) and not Shop.sell(bag, 8) and bag.snapshot() == before, "invalid indices are atomic rejections")
	bag.gold = 100
	while bag.first_empty() != -1:
		bag.accept_loot("health_potion", 0)
	before = bag.snapshot()
	check(not Shop.buy(bag, 1) and bag.snapshot() == before, "full bag purchase rejected without debit")
	check(Shop.sell(bag, 0) and Shop.buy(bag, 1) and bag.gold == 89, "sale frees capacity for purchase")
	check(bag.equip(0) and not Shop.sell(bag, 0) and bag.weapon == "rusted_blade", "equipped item cannot sell through empty slot")
	var world = Forest.instantiate()
	root.add_child(world)
	world.smoke_mode = true
	world.set_physics_process(false)
	world.player.set_physics_process(false)
	for enemy in get_nodes_in_group(&"enemies"):
		enemy.set_physics_process(false)
	check(not world.gateway.enabled and not world.player.inventory_open, "normal startup no research or shop")
	world.inventory.gold = 100
	world.gateway.observation_event.connect(func(r: Dictionary): observed.append(r))
	world.gateway.truth_record.connect(func(r: Dictionary): truths.append(r))
	world.gateway.enabled = true
	check(not world.try_buy(1) and world.inventory.gold == 100, "closed panel rejects purchase")
	world.move_panel_selection(1)
	check(world.selected_slot == 0, "closed panel ignores selection")
	world.player.inventory_open = true
	world.move_panel_selection(-1)
	check(world.selected_slot == 7, "bag previous wraps")
	world.move_panel_selection(1)
	check(world.selected_slot == 0, "bag next wraps")
	world.panel = WorldScript.PanelMode.BUY
	world.move_panel_selection(-1)
	check(world.shop_row == 8 and world.selected_slot == 0, "shop independent selection wraps")
	world.move_panel_selection(1)
	check(world.shop_row == 0, "shop next wraps")
	check(world.try_buy(3) and world.inventory.gold == 64 and world.inventory.slots[0] == "moonsteel_blade", "world purchase debits and transfers")
	check(truths.back()["state"]["gold_delta"] == -36 and truths.back()["state"]["transaction_item_id"] == "moonsteel_blade", "buy private delta and item recorded")
	check(observed.back()["payload"] == {"shop_row": 3} and not observed.back().has("state"), "public buy only exposes requested row")
	check(not world.try_sell(0) and world.inventory.gold == 64, "buy panel blocks sell shortcut")
	world.panel = WorldScript.PanelMode.BAG
	check(world.try_equip(0) and world.player.stats.effective_damage() == 18, "purchased gear changes real attack")
	check(not world.try_sell(0) and world.inventory.weapon == "moonsteel_blade", "cannot sell equipped item directly")
	check(world.try_unequip("weapon") and world.player.stats.effective_damage() == 12, "unequip before sale restores attack")
	world.panel = WorldScript.PanelMode.SELL
	check(world.try_sell(0) and world.inventory.gold == 82, "world resale credits exactly 18")
	check(truths.back()["state"]["gold_delta"] == 18 and observed.back()["payload"] == {"slot": 0}, "sale private delta and public slot separate")
	check(not world.try_sell(0) and world.inventory.gold == 82, "repeated sale rejected")
	world.panel = WorldScript.PanelMode.BUY
	check(world.try_buy(0) and world.inventory.gold == 72, "potion purchase")
	world.panel = WorldScript.PanelMode.BAG
	var n: int = world.loot_root.get_child_count()
	check(world.try_drop(0) and world.inventory.slots[0] == "" and world.inventory.gold == 72, "discard transfers item without gold")
	var drop = world.loot_root.get_child(n)
	check(drop.item_id == "health_potion" and drop.gold == 0 and drop.global_position.is_equal_approx(world.player.global_position), "discard creates recoverable ground object")
	check(truths.back()["state"]["created_drop_id"] == drop.drop_id, "private discard identity")
	check(not world.try_drop(0) and world.loot_root.get_child_count() == n + 1, "repeated discard does not duplicate loot")
	world.player.inventory_open = false
	check(world.try_pickup() and world.inventory.slots[0] == "health_potion" and world.inventory.gold == 72, "discard can be recovered without gold generation")
	world.player.inventory_open = true
	world.panel = WorldScript.PanelMode.BUY
	world.player.action = Player.Action.RECOVERY
	before = world.inventory.snapshot()
	check(not world.try_buy(1) and world.inventory.snapshot() == before, "busy state rejects trading")
	world.player.action = Player.Action.READY
	world.player.immune_timer = 0.0
	world.player.receive_hit(999, Vector2.ZERO)
	check(world.ended and not world.player.inventory_open and world.panel == WorldScript.PanelMode.BAG, "death closes shop and resets panel")
	check(not world.try_buy(1) and not world.try_sell(0) and not world.try_drop(0), "death rejects all new transactions")
	var paired := observed.size() == truths.size()
	for i in range(mini(observed.size(), truths.size())):
		paired = paired and observed[i]["action_id"] == truths[i]["action_id"] and not observed[i].has("true_outcome") and not observed[i].has("state")
	check(paired, "every transaction request has separate private truth")
	var probe := "旅行商店购买出售金币不足背包已满丢弃卸下商品价格"
	var glyphs := true
	for i in range(probe.length()):
		glyphs = glyphs and Zh.FONT.has_char(probe.unicode_at(i))
	check(glyphs, "shop Chinese glyph coverage")
	var footer := "W/S或↑↓选择  Enter购买  Tab切换  T返回背包  B关闭"
	check(Zh.FONT.get_string_size(footer, HORIZONTAL_ALIGNMENT_LEFT, -1, Zh.fit_size(footer, 10, 350)).x <= 350, "shop footer fits")
	world.queue_free()
	await process_frame
	print("SHADOWFALL_SHOP: ", "PASS" if failures == 0 else "FAIL", " failures=", failures, " checks=", checks)
	quit(0 if failures == 0 else 1)
