extends SceneTree

const Zh = preload("res://scripts/ui/zh_cn.gd")
const Catalog = preload("res://scripts/inventory/item_catalog.gd")
const Forest = preload("res://scenes/forest.tscn")
var checks := 0
var failures := 0

func _initialize() -> void:
	call_deferred("_run")

func check(ok: bool, description: String) -> void:
	checks += 1
	if ok:
		print("PASS: ", description)
	else:
		failures += 1
		printerr("FAIL: ", description)

func _run() -> void:
	check(Zh.ITEM_NAMES.size() == Catalog.ITEMS.size(), "all catalog entries translated")
	var all_names := true
	for id in Catalog.ITEMS:
		all_names = all_names and Zh.ITEM_NAMES.has(id) and Zh.item_name(id) != Catalog.item_name(id)
	check(all_names, "localized names preserve stable item IDs")
	check(Zh.item_name("") == "空" and Zh.item_name("invalid") == "未知物品", "empty and unknown names")
	check(Zh.quality_name("common") == "普通" and Zh.quality_name("rare") == "稀有" and Zh.quality_name("epic") == "史诗", "quality labels")
	check(Zh.cooldown(0.0) == "就绪" and Zh.cooldown(1.25).ends_with("秒"), "cooldown labels")
	var font_ok := true
	var probe := "暗影陨落幽影森林生命法力体力经验等级攻击防御金币波次击杀背包装备寒霜新星奥术飞弹暴击阵亡药水锈蚀稀有史诗"
	for i in range(probe.length()):
		if not Zh.FONT.has_char(probe.unicode_at(i)):
			font_ok = false
			printerr("Missing glyph: ", probe.substr(i, 1))
	check(font_ok, "installed font covers representative Chinese glyphs")
	var sample := "WASD移动  左键攻击  右键技能  空格翻滚  E拾取  B背包  H药水  R重开"
	var size := Zh.fit_size(sample, 9, 468)
	check(Zh.FONT.get_string_size(sample, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x <= 468, "controls fit footer")
	var world = Forest.instantiate()
	root.add_child(world)
	world.smoke_mode = true
	world.set_physics_process(false)
	world.player.set_physics_process(false)
	for enemy in get_nodes_in_group(&"enemies"):
		enemy.set_physics_process(false)
	check(str(world.hud.notice).contains("史莱姆"), "initial wave notice localized")
	var loot = world.spawn_loot(world.player.global_position, "rusted_blade", 5)
	check(world.try_pickup() and world.hud.notice == "锈蚀之刃" and world.inventory.slots[0] == "rusted_blade", "pickup displays Chinese but commits original ID")
	check(world.try_equip(0) and world.hud.notice == "装备已穿戴" and world.inventory.weapon == "rusted_blade", "equip displays Chinese but commits original ID")
	check(not world.gateway.enabled, "research disabled by default")
	check(world.state_snapshot()["equipped_weapon"] == "rusted_blade", "truth retains original ID")
	world.queue_free()
	await process_frame
	print("SHADOWFALL_LOCALIZATION: ", "PASS" if failures == 0 else "FAIL", " failures=", failures, " checks=", checks)
	quit(0 if failures == 0 else 1)
