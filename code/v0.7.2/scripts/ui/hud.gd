extends Control

const Difficulty = preload("res://scripts/core/difficulty.gd")
const QuestBook = preload("res://scripts/quests/quest_book.gd")
const Dungeon = preload("res://scripts/world/dungeon.gd")
const Exploration = preload("res://scripts/world/exploration.gd")
const Zh = preload("res://scripts/ui/zh_cn.gd")
const Profile = preload("res://scripts/combat/weapon_profile.gd")
const Skills = preload("res://scripts/combat/skills.gd")
const Progress = preload("res://scripts/combat/skill_progress.gd")
const Shop = preload("res://scripts/inventory/shop.gd")
const Catalog = preload("res://scripts/inventory/item_catalog.gd")
const Art = preload("res://scripts/presentation/visual_art.gd")
var polished := false
var world
var stats
var player
var wave := 1
var kills := 0
var notice := ""
var notice_timer := 0.0
var game_over := false

func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE

func _process(delta: float) -> void:
	notice_timer = maxf(0.0, notice_timer - delta)
	queue_redraw()

func message(value: String) -> void:
	notice = value
	notice_timer = 1.7

func _bar(rect: Rect2, fraction: float, color: Color) -> void:
	draw_rect(rect, Color("101820"))
	draw_rect(Rect2(rect.position, Vector2(rect.size.x * clampf(fraction, 0.0, 1.0), rect.size.y)), color)
	if polished:
		var fill_width := rect.size.x * clampf(fraction,0.0,1.0)
		if fill_width > 2.0:
			draw_rect(Rect2(rect.position+Vector2(1,1),Vector2(fill_width-2.0,1.5)),color.lightened(0.3))
			draw_rect(Rect2(rect.position+Vector2(1,rect.size.y-2),Vector2(fill_width-2.0,1)),color.darkened(0.2))
	draw_rect(rect, Color("777a72"), false, 1)

func _label(at: Vector2, value: String, size_px: int = 11, color: Color = Color("e0dfce"), width: float = -1.0, alignment: HorizontalAlignment = HORIZONTAL_ALIGNMENT_LEFT) -> void:
	var fitted := Zh.fit_size(value, size_px, width)
	if polished:
		draw_string_outline(Zh.FONT, at, value, alignment, width, fitted, 1, Color("111923"))
	draw_string(Zh.FONT, at, value, alignment, width, fitted, color)

func _draw() -> void:
	if stats == null:
		return
	draw_rect(Rect2(0, 0, 480, 44), Color("171e27"))
	draw_rect(Rect2(0, 43, 480, 1), Color("77765c"))
	_label(Vector2(10, 13), ("暗影陨落 / 灰烬镇" if world != null and world.in_town else ("暗影陨落 / 遗忘地牢" if world != null and world.in_dungeon else "暗影陨落 / 幽影森林")), 11, Color("c9b58c"), 150)
	_label(Vector2(169, 13), "体力 %d/%d" % [floori(stats.stamina), int(stats.max_stamina)], 10, Color("e0dfce"), 75)
	_bar(Rect2(249, 6, 59, 7), stats.stamina / stats.max_stamina, Color("71b8bc"))
	_label(Vector2(10, 25), "生命 %d/%d" % [stats.hp, stats.max_hp], 10, Color("e0dfce"), 145)
	_bar(Rect2(10, 29, 145, 9), float(stats.hp) / stats.max_hp, Color("b44f5c"))
	_label(Vector2(169, 25), "等级 %d  经验 %d/%d" % [stats.level, stats.exp, stats.required_exp()], 10, Color("e0dfce"), 139)
	_bar(Rect2(169, 29, 139, 9), float(stats.exp) / stats.required_exp(), Color("bfa36a"))
	_label(Vector2(325, 15), ("安全区域 | 击杀 %d" % kills if world != null and world.in_town else ("房间 %d/3 | 击杀 %d" % [world.dungeon.cleared_count(), kills] if world != null and world.in_dungeon else ("清理 %d | 击杀 %d" % [world.exploration.completed, kills] if world != null and world.exploration_mode else "波次 %d | 击杀 %d" % [wave, kills]))), 11, Color("e0dfce"), 145)
	_label(Vector2(325, 29), "攻击 %d  法力 %d/%d" % [stats.effective_damage(), floori(stats.mp), int(stats.max_mp)], 10, Color("e0dfce"), 145)
	_bar(Rect2(325, 33, 145, 5), stats.mp / stats.max_mp, Color("729fd9"))
	draw_rect(Rect2(0, 250, 480, 20), Color("171e27"))
	_label(Vector2(6, 258), ("WASD移动 左/右键战斗 空格翻滚 E交互 B背包 M地图 H药水 R重开" if world != null and world.exploration_mode and not world.in_town else "WASD移动 左/右键战斗 空格翻滚 E交互 B背包 T商店 K强化 H药水 R重开"), 9, Color("e0dfce"), 468)
	if world != null and world.quest_mode:
		draw_rect(Rect2(0, 250, 480, 10), Color("171e27"))
		_label(Vector2(6, 258), "WASD移动 左/右键战斗 空格翻滚 E交互 B背包 J任务 M地图 H药水 R重开", 9, Color("e0dfce"), 468)
	if world != null and world.has_method("save_checkpoint"):
		draw_rect(Rect2(0,250,480,10),Color("171e27"))
		_label(Vector2(6,258),"WASD移动 左/右键战斗 空格翻滚 E交互 B背包 J任务 M地图 H药水 F5存档 Esc菜单",9,Color("e0dfce"),468)
		if not player.inventory_open and not game_over:
			_label(Vector2(305,249),"%s · F9性能" % Difficulty.label(player.difficulty_id),8,Color("b1b8b8"),165)
	if player != null:
		for i in range(3 if player.progress.unlocked.size() == 3 else 0):
			var status := Zh.cooldown(player.skill_cooldowns[i]) if player.progress.can_cast(i) else "未解锁"
			_label(Vector2(6 + i * 158, 268), "%d %s %d法力 %s" % [i + 1, Progress.NAMES[i], int(Skills.cost(i)), status], 9, Color("9fe4ff") if player.selected_skill == i else Color("9aa3ae"), 154)
		if player.progress.unlocked.size() == 6:
			for i in range(6):
				var status := Zh.cooldown(player.skill_cooldowns[i]) if player.progress.can_cast(i) else "锁"
				if polished:
					var tint := Color("9fe4ff") if player.selected_skill == i else Color("9aa3ae")
					var x := 4 + i * 79
					draw_rect(Rect2(x,260,76,10),Color("344758") if player.selected_skill == i else Color("202a35"))
					Art.skill_icon(self,Vector2(x+5,265),i,tint)
					_label(Vector2(x+11,268), "%d %s %s" % [i + 1, Progress.NAMES[i], status], 8,tint,65)
				else:
					_label(Vector2(4 + i * 79, 268), "%d %s %s" % [i + 1, Progress.NAMES[i], status], 8, Color("9fe4ff") if player.selected_skill == i else Color("9aa3ae"), 78)
	if polished and world != null and not game_over and not player.inventory_open and is_instance_valid(world.sound_bank):
		var audio_text := "F6 静音 | F7/F8 音量 %d%%" % world.sound_bank.volume_percent
		if world.sound_bank.muted:
			audio_text = "F6 恢复音效 | 已静音"
		_label(Vector2(9,249),audio_text,8,Color("b1b8b8"),290)
	if world != null and not game_over:
		_label(Vector2(9, 239), "金币 %d  防御 %d  药水 %d" % [world.inventory.gold, stats.defense, world.inventory.potion_count()], 10, Color("e7bb58"), 290)
		if not player.inventory_open:
			_label(Vector2(305, 239), world.interaction_hint(), 10, Color("e7bb58"), 165)
	if world != null and world.exploration_mode and not world.in_town and not player.inventory_open and not game_over:
		if world.in_dungeon:
			_draw_dungeon_minimap()
		else:
			_draw_minimap()
	if world != null and world.quest_mode and not player.inventory_open and not game_over:
		_draw_quest_tracker()
	if world != null and world.boss_mode and world.in_dungeon and world.boss_started and not world.boss_defeated and not player.inventory_open and not game_over and is_instance_valid(world.boss_actor):
		_draw_boss_bar()
	if notice_timer > 0.0 and not game_over:
		draw_rect(Rect2(105, 49, 270, 20), Color(0.08, 0.1, 0.13, 0.88))
		_label(Vector2(110, 63), notice, 12, Color("ebcb82"), 260, HORIZONTAL_ALIGNMENT_CENTER)
	if world != null and player.inventory_open and not game_over:
		if world.panel == 0:
			_draw_bag()
		elif world.panel == 3:
			_draw_skills()
		elif world.panel == 4:
			_draw_quests()
		elif world.panel == 5:
			_draw_ending()
		else:
			_draw_shop()
	if game_over:
		draw_rect(Rect2(0, 44, 480, 206), Color(0.04, 0.05, 0.08, 0.84))
		_label(Vector2(0, 125), "你已阵亡", 18, Color("ef9191"), 480, HORIZONTAL_ALIGNMENT_CENTER)
		_label(Vector2(0, 148), ("按 Esc 或 R 返回菜单选项" if world != null and world.has_method("save_checkpoint") else "按 R 重新开始"), 13, Color("e0dfce"), 480, HORIZONTAL_ALIGNMENT_CENTER)

func _panel_frame(rect: Rect2) -> void:
	draw_rect(rect, Color("121b25"))
	draw_rect(rect, Color("9b8965"), false)
	if polished:
		draw_rect(Rect2(rect.position+Vector2(2,2),Vector2(rect.size.x-4,31)),Color("1d2935"))
		for corner in [rect.position+Vector2(2,2),Vector2(rect.end.x-2,rect.position.y+2),Vector2(rect.position.x+2,rect.end.y-2),rect.end-Vector2(2,2)]:
			draw_rect(Rect2(corner-Vector2(1,1),Vector2(2,2)),Color("ddc28a"))

func _draw_bag() -> void:
	var bag = world.inventory
	_panel_frame(Rect2(51, 48, 378, 197))
	_label(Vector2(62, 61), "背包  |  金币 %d" % bag.gold, 12, Color("e7bb58"), 350)
	_label(Vector2(62, 73), ("安全区域，按 B 关闭" if world.in_town else "战斗仍在继续，按 B 关闭"), 10, Color("ff9292"), 350)
	_label(Vector2(62, 86), "物品 (%d/%d)" % [bag.slots.size() - bag.slots.count(""), bag.slots.size()], 10)
	var first_row := clampi(world.selected_slot - 7, 0, maxi(0, bag.slots.size() - 8))
	for i in range(first_row, mini(bag.slots.size(), first_row + 8)):
		var y := 90 + (i - first_row) * 15
		var item_id: String = bag.slots[i]
		if i == world.selected_slot:
			draw_rect(Rect2(60, y, 186, 14), Color("364757"))
		var text := "%d  %s%s" % [i + 1, Zh.item_name(item_id), " ×%d" % bag.quantity(i) if bag.quantity(i) > 1 else ""]
		_label(Vector2(64, y + 11), text, 10, Catalog.color(item_id), 178)
	_label(Vector2(255, 86), "已装备", 10, Color("e7bb58"))
	_label(Vector2(255, 102), "武器：" + Zh.item_name(bag.weapon), 10, Catalog.color(bag.weapon), 164)
	_label(Vector2(255, 116), "攻击 +%d" % stats.equipment_attack, 10)
	_label(Vector2(255, 134), "护甲：" + Zh.item_name(bag.armor), 10, Catalog.color(bag.armor), 164)
	_label(Vector2(255, 148), "防御 +%d" % stats.defense, 10)
	var selected: String = bag.slots[world.selected_slot]
	var kind := Catalog.kind(selected)
	var detail := "空槽位"
	match kind:
		"weapon": detail = "攻击 +%d (差%+d)" % [Catalog.bonus(selected), Catalog.bonus(selected) - Catalog.bonus(bag.weapon)]
		"armor": detail = "防御 +%d (差%+d)" % [Catalog.bonus(selected), Catalog.bonus(selected) - Catalog.bonus(bag.armor)]
		"potion": detail = "最多恢复 %d 生命" % Catalog.bonus(selected)
	_label(Vector2(255, 168), detail, 10, Catalog.color(selected), 164)
	var quality := Zh.quality_name(str(Catalog.info(selected).get("quality", "")))
	if kind == "weapon":
		quality += " 距离%d %.2f秒" % [roundi(Profile.reach(selected)), Profile.windup(selected) + Profile.recovery(selected)]
	_label(Vector2(255, 185), quality, 10, Catalog.color(selected), 164)
	_label(Vector2(255, 214), Zh.gear_effect(selected), 9, Catalog.color(selected), 164)
	if Shop.sell_price(selected) > 0:
		_label(Vector2(255, 201), "售价 %d 金币" % Shop.sell_price(selected), 10, Color("e7bb58"), 164)
	_label(Vector2(62, 225), "W/S或↑↓  Enter使用/穿戴  U/I卸下  X丢弃  F出售", 10, Color("e0dfce"), 350)
	_label(Vector2(62, 239), notice if notice_timer > 0.0 else ("T商店 K技能强化 B关闭" if world.in_town else "B关闭 | 回镇交易与强化"), 10, Color("e7bb58"), 350)

func _draw_shop() -> void:
	var bag = world.inventory
	var buying: bool = world.panel == 1
	_panel_frame(Rect2(51, 48, 378, 197))
	_label(Vector2(62, 61), ("灰烬镇商店 | 金币 %d" if world.in_town else "旅行商店 | 金币 %d") % bag.gold, 12, Color("e7bb58"), 350)
	_label(Vector2(62, 73), ("安全区域 | Tab 切换购买/出售" if world.in_town else "战斗继续 | Tab 切换购买/出售"), 10, Color("ff9292"), 350)
	_label(Vector2(62, 86), "购买商品" if buying else "出售背包物品", 10, Color("e7bb58"))
	var count: int = Shop.count(bag.expanded) if buying else bag.slots.size()
	var active: int = world.shop_row if buying else world.selected_slot
	var first_row := clampi(active - 7, 0, maxi(0, count - 8))
	for i in range(first_row, mini(count, first_row + 8)):
		var y := 90 + (i - first_row) * 15
		var item_id: String = Shop.item_at(i, bag.expanded) if buying else bag.slots[i]
		var price := Shop.buy_price(item_id) if buying else Shop.sell_price(item_id)
		if i == active:
			draw_rect(Rect2(60, y, 211, 14), Color("364757"))
		_label(Vector2(64, y + 11), "%d %s%s" % [i + 1, Zh.item_name(item_id), " ×%d" % bag.quantity(i) if not buying and bag.quantity(i) > 1 else ""], 10, Catalog.color(item_id), 130)
		_label(Vector2(196, y + 11), "%d金" % price if price > 0 else "—", 10, Color("e7bb58"), 70)
	var selected: String = Shop.item_at(active, bag.expanded) if buying else bag.slots[active]
	var cost := Shop.buy_price(selected) if buying else Shop.sell_price(selected)
	_label(Vector2(280, 86), "详情", 10, Color("e7bb58"))
	_label(Vector2(280, 102), Zh.item_name(selected), 11, Catalog.color(selected), 136)
	_label(Vector2(280, 116), Zh.quality_name(str(Catalog.info(selected).get("quality", ""))), 10, Catalog.color(selected), 136)
	var detail := "空槽位"
	match Catalog.kind(selected):
		"weapon": detail = "攻击 +%d (差%+d)" % [Catalog.bonus(selected), Catalog.bonus(selected) - Catalog.bonus(bag.weapon)]
		"armor": detail = "防御 +%d (差%+d)" % [Catalog.bonus(selected), Catalog.bonus(selected) - Catalog.bonus(bag.armor)]
		"potion": detail = "恢复 %d 生命" % Catalog.bonus(selected)
	_label(Vector2(280, 134), detail, 10, Color("e0dfce"), 136)
	_label(Vector2(280, 149), "价格 %d 金币" % cost, 10, Color("e7bb58"), 136)
	_label(Vector2(280, 165), "背包 %d/%d" % [bag.slots.size() - bag.slots.count(""), bag.slots.size()], 10, Color("e0dfce"), 136)
	if buying and cost > 0:
		var reason := "可购买"
		if not bag.can_accept(selected):
			reason = "背包已满"
		elif bag.gold < cost:
			reason = "金币不足"
		_label(Vector2(280, 181), reason, 10, Color("ff9292") if reason != "可购买" else Color("9de5a4"), 136)
	_label(Vector2(280, 200), Zh.gear_effect(selected), 9, Catalog.color(selected), 136)
	if Catalog.kind(selected) == "weapon":
		_label(Vector2(280, 213), "距离%d %.2f秒" % [roundi(Profile.reach(selected)), Profile.windup(selected) + Profile.recovery(selected)], 9, Catalog.color(selected), 136)
	_label(Vector2(62, 225), "W/S或↑↓选择  Enter%s  Tab切换  T返回背包  B关闭" % ("购买" if buying else "出售"), 10, Color("e0dfce"), 350)
	_label(Vector2(62, 239), notice if notice_timer > 0.0 else "已装备物品须先卸下再出售", 10, Color("e7bb58"), 350)

func _draw_skills() -> void:
	var progress = player.progress
	_panel_frame(Rect2(51, 48, 378, 197))
	_label(Vector2(62, 63), "技能强化 | 金币 %d" % world.inventory.gold, 12, Color("e7bb58"), 350)
	_label(Vector2(62, 77), ("安全区域 | 每次升级伤害+20%或范围+15%" if world.in_town else "战斗继续 | 每次升级伤害+20%或范围+15%"), 10, Color("ff9292"), 350)
	var first_row := clampi(world.skill_row - 6, 0, maxi(0, progress.row_count() - 7))
	for i in range(first_row, mini(progress.row_count(), first_row + 7)):
		var y := 87 + (i - first_row) * 17
		var cost: int = progress.price(i)
		if i == world.skill_row:
			draw_rect(Rect2(60, y, 210, 16), Color("364757"))
		_label(Vector2(64, y + 12), progress.row_label(i), 10, Color("e0dfce"), 140)
		_label(Vector2(210, y + 12), "%d金" % cost if cost > 0 else "—", 10, Color("e7bb58"), 57)
	var slot: int = progress.row_slot(world.skill_row)
	_label(Vector2(280, 96), Progress.NAMES[slot], 11, Color("9fe4ff"), 136)
	_label(Vector2(280, 114), "伤害 %d" % progress.power(slot, stats.effective_damage()), 10, Color("e0dfce"), 136)
	_label(Vector2(280, 132), "射程 %d" % roundi(progress.reach(slot)) if slot in [1, 5] else "半径 %d" % roundi(progress.reach(slot)), 10, Color("e0dfce"), 136)
	_label(Vector2(280, 150), "法力 %d" % int(Skills.cost(slot)), 10, Color("e0dfce"), 136)
	_label(Vector2(280, 168), "已解锁" if progress.can_cast(slot) else "未解锁", 10, Color("e7bb58"), 136)
	_label(Vector2(62, 225), "W/S或↑↓选择 Enter购买/强化 K或B关闭", 10, Color("e0dfce"), 350)
	_label(Vector2(62, 239), notice if notice_timer > 0.0 else "强化仅作用于对应技能，重开时重置", 10, Color("e7bb58"), 350)


func _draw_minimap() -> void:
	var map = world.exploration
	if not map.show_map:
		_label(Vector2(375, 57), "M 显示地图", 9, Color("e7bb58"), 96)
		return
	var origin := Vector2(366, 76)
	var size := Vector2(105, 59.5)
	var scale := size / Vector2(960, 544)
	draw_rect(Rect2(362, 61, 113, 82), Color(0.06, 0.09, 0.11, 0.92))
	_label(Vector2(366, 72), "探索 %d%% | M" % map.percent(), 9, Color("e7bb58"), 105)
	draw_rect(Rect2(origin, size), Color("172320"))
	for cell in map.visited:
		var pos := origin + Vector2(cell) * Vector2(64, 68) * scale
		draw_rect(Rect2(pos, Vector2(64, 68) * scale), Color("4c6954"))
	for i in range(map.camps.size()):
		var camp: Dictionary = map.camps[i]
		if camp["discovered"]:
			var pos: Vector2 = origin + Exploration.CENTERS[i] * scale
			draw_circle(pos, 2.4, Color("92cda1") if camp["phase"] == "cleared" else Color("e28270"))
	if world.dungeon_mode and world.dungeon_unlocked():
		draw_circle(origin + Dungeon.FOREST_ENTRY * scale, 2.5, Color("b7a0d8"))
	draw_circle(origin + Vector2(36, 149) * scale, 2.3, Color("83c3ff"))
	draw_circle(origin + player.global_position * scale, 2.7, Color("fff1b7"))
	draw_rect(Rect2(origin, size), Color("879a86"), false, 1.0)


func _draw_dungeon_minimap() -> void:
	var map = world.dungeon
	if not map.show_map:
		_label(Vector2(375, 57), "M 显示地图", 9, Color("e7bb58"), 96)
		return
	var origin := Vector2(366, 76)
	var size := Vector2(105, 59.5)
	var scale := size / Dungeon.SIZE
	draw_rect(Rect2(362, 61, 113, 82), Color(0.06, 0.09, 0.11, 0.92))
	_label(Vector2(366,72),"地牢 %d/3 | M" % map.cleared_count(),9,Color("e7bb58"),105)
	draw_rect(Rect2(origin,size),Color("172320"))
	for i in range(3):
		var tint := Color("293139")
		if map.discovered.has(i):
			tint = Color("4c6954") if map.rooms[i]["phase"] == "cleared" else Color("65526b")
		draw_rect(Rect2(origin + Vector2(i*35+1,1),Vector2(33,57)),tint)
		if map.discovered.has(i):
			draw_circle(origin + map.chest_at(i)*scale,2.0,Color("526253") if map.rooms[i]["opened"] else Color("e7bb58"))
	for i in range(2):
		if map.rooms[i]["phase"] != "cleared":
			draw_line(origin+Vector2((i+1)*35,0),origin+Vector2((i+1)*35,59.5),Color("ba8299"),2.0)
	draw_circle(origin+Dungeon.EXIT*scale,2.3,Color("83c3ff"))
	if map.cleared_count()==3:
		draw_circle(origin+Dungeon.BOSS_GATE*scale,2.4,Color("e7bb58"))
	draw_circle(origin+player.global_position*scale,2.7,Color("fff1b7"))
	draw_rect(Rect2(origin,size),Color("879a86"),false,1.0)


func _draw_quest_tracker() -> void:
	var row: int = world.quests.main_row()
	var text := "主线：等待首领战开放"
	if world.boss_mode:
		text = "暗影领主已击败，返回灰烬镇" if world.boss_defeated else "主线：前往地牢挑战暗影领主"
	if world.ending_mode and world.story_completed():
		text = "主线已通关 · 回镇按V回顾"
	if row >= 0:
		var metrics: Dictionary = world.quest_metrics()
		var definition: Dictionary = world.quests.definitions[row]
		var state: String = world.quests.status(row, metrics)
		if state == "available": text = "主线：与灰烬镇长老对话"
		elif state == "ready": text = "主线：返回长老处领取奖励"
		else: text = "%s %d/%d" % [definition["goal"], world.quests.progress(row, metrics), definition["target"]]
	draw_rect(Rect2(8, 71, 211, 18), Color(0.07, 0.10, 0.13, 0.86))
	_label(Vector2(12, 84), text, 10, Color("e7bb58"), 203)

func _draw_quests() -> void:
	var metrics: Dictionary = world.quest_metrics()
	var at_elder: bool = world.elder_available()
	_panel_frame(Rect2(34, 48, 412, 197))
	_label(Vector2(44, 62), "村庄长老 · 任务委托" if at_elder else "冒险日志 · 只读", 12, Color("e7bb58"), 392)
	_label(Vector2(44, 76), ("灰烬镇迎来了黎明。" if world.ending_mode and world.story_completed() else "暗影侵蚀正在蔓延。") if at_elder else "战斗继续，返回长老处接受或交付任务。", 10, Color("e0dfce"), 392)
	for i in range(world.quests.definitions.size()):
		var d: Dictionary = world.quests.definitions[i]
		var state: String = world.quests.status(i, metrics)
		var y := 84 + i * (18 if world.ending_mode else 20)
		if i == world.quest_row: draw_rect(Rect2(42, y, 196, 17 if world.ending_mode else 19), Color("364757"))
		var tint := Color("9de5a4") if state == "claimed" or state == "ready" else (Color("7e8793") if state == "locked" else Color("e0dfce"))
		_label(Vector2(46, y + 12), ("主 " if world.quests.is_main(i) else "支 ") + str(d["name"]), 10, tint, 128)
		_label(Vector2(177, y + 12), str(QuestBook.LABELS[state]), 10, tint, 57)
	var row: int = world.quest_row
	var d: Dictionary = world.quests.definitions[row]
	var state: String = world.quests.status(row, metrics)
	_label(Vector2(247, 97), str(d["name"]), 12, Color("e7bb58"), 189)
	_label(Vector2(247, 114), str(d["dialogue"][0]), 10, Color("e0dfce"), 189)
	_label(Vector2(247, 129), str(d["dialogue"][1]), 10, Color("e0dfce"), 189)
	_label(Vector2(247, 149), str(d["goal"]), 10, Color("9fe4ff"), 189)
	_label(Vector2(247, 165), "进度 %d/%d" % [world.quests.progress(row, metrics), d["target"]], 10, Color("e0dfce"), 189)
	_label(Vector2(247, 181), "奖励 %d金币 / %d经验" % [d["gold"], d["xp"]], 10, Color("e7bb58"), 189)
	var prompt := "返回长老处交互"
	if at_elder:
		match state:
			"available": prompt = "Enter 接受任务"
			"ready": prompt = "Enter 领取奖励"
			"active": prompt = "完成目标后返回"
			"locked": prompt = "先完成前置主线"
			"claimed": prompt = "奖励已领取"
	_label(Vector2(247, 201), prompt, 10, Color("9de5a4"), 189)
	_label(Vector2(44, 223), "W/S或↑↓选择  Enter接受/交付  J/B/E关闭", 10, Color("e0dfce"), 392)
	_label(Vector2(44, 239), notice if notice_timer > 0.0 else "主线按顺序完成，支线自由选择。", 10, Color("e7bb58"), 392)

func _draw_boss_bar() -> void:
	var boss = world.boss_actor
	var tint := Color("b38be5") if boss.stage == 1 else (Color("ed9d72") if boss.stage == 2 else Color("f0c86b"))
	draw_rect(Rect2(92,214,296,24),Color(0.07,0.09,0.13,0.94))
	_label(Vector2(96,224),"暗影领主 · 阶段 %d/3   %d/%d%s" % [boss.stage,boss.hp,boss.max_hp," 转阶段无敌" if boss.transition_timer > 0.0 else ""],10,tint,288,HORIZONTAL_ALIGNMENT_CENTER)
	_bar(Rect2(96,227,288,7),float(boss.hp)/boss.max_hp,tint)
	for threshold: float in [0.35,0.7]:
		draw_line(Vector2(96+288*threshold,227),Vector2(96+288*threshold,234),Color("e0dfce"),1.0)


func _draw_ending() -> void:
	var result: Dictionary = world.completion_snapshot()
	if result.is_empty(): return
	draw_rect(Rect2(0,44,480,206),Color(0.04,0.05,0.08,0.93))
	_panel_frame(Rect2(38,48,404,197))
	_label(Vector2(45,68),"破晓之时 · 主线通关",17,Color("f3d780"),390,HORIZONTAL_ALIGNMENT_CENTER)
	_label(Vector2(45,85),"暗影领主已倒下，灰烬镇迎来了黎明。",11,Color("e0dfce"),390,HORIZONTAL_ALIGNMENT_CENTER)
	_label(Vector2(45,100),"长老：愿你的勇气照亮余下的旅途。",10,Color("c9b58c"),390,HORIZONTAL_ALIGNMENT_CENTER)
	var seconds: int = result["elapsed_seconds"]
	var duration := "%02d:%02d:%02d" % [floori(seconds/3600.0), floori(seconds/60.0)%60, seconds%60]
	_label(Vector2(56,124),"冒险时长  " + duration,11,Color("e0dfce"),180)
	_label(Vector2(252,124),"通关等级  %d" % result["level"],11,Color("e0dfce"),174)
	_label(Vector2(56,142),"累计击杀  %d" % result["kills"],11,Color("e0dfce"),180)
	_label(Vector2(252,142),"森林探索  %d%%" % result["exploration_percent"],11,Color("e0dfce"),174)
	_label(Vector2(56,160),"不同营地  %d/4" % result["camps"],11,Color("e0dfce"),180)
	_label(Vector2(252,160),"地牢房间  %d/3" % result["rooms"],11,Color("e0dfce"),174)
	_label(Vector2(56,178),"任务交付  %d/%d" % [result["quests_claimed"],result["quests_total"]],11,Color("e0dfce"),180)
	_label(Vector2(252,178),"持有金币  %d" % result["gold"],11,Color("e0dfce"),174)
	_label(Vector2(45,198),"最终任务奖励：200金币 / 150经验（已到账）",11,Color("e7bb58"),390,HORIZONTAL_ALIGNMENT_CENTER)
	_label(Vector2(45,218),"Enter 继续探索 · V/B/J/E 关闭",11,Color("9de5a4"),390,HORIZONTAL_ALIGNMENT_CENTER)
	_label(Vector2(45,234),("首次通关记录 · 回镇按V回顾 · F5保存" if world.has_method("save_checkpoint") else "首次通关记录 · 回镇按V回顾 · 本局尚无磁盘存档"),9,Color("9aa3ae"),390,HORIZONTAL_ALIGNMENT_CENTER)
