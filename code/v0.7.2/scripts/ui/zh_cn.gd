extends RefCounted

# Presentation-only localization. Never use these names as serialized IDs.
const FONT = preload("res://assets/fonts/zh_cn_system.tres")
const ITEM_NAMES := {
	"rusted_blade": "锈蚀之刃",
	"moonsteel_blade": "月钢之剑",
	"shadowfang": "暗影獠牙",
	"leather_armor": "皮革护甲",
	"warden_armor": "守卫护甲",
	"nightguard": "夜幕守护",
	"sunforged_blade": "曜日圣剑",
	"dawnplate": "曙光战甲",
	"iron_greatsword": "霜铁巨剑",
	"ember_staff": "余烬法杖",
	"dusk_twins": "暮光双刃",
	"health_potion": "生命药水"
}
const QUALITY_NAMES := {"common": "普通", "rare": "稀有", "epic": "史诗", "legendary": "传说"}

static func item_name(id: String) -> String:
	if id.is_empty():
		return "空"
	return str(ITEM_NAMES.get(id, "未知物品"))

static func quality_name(id: String) -> String:
	return str(QUALITY_NAMES.get(id, ""))

static func cooldown(seconds: float) -> String:
	return "就绪" if seconds <= 0.00001 else "%.1f秒" % seconds

static func fit_size(value: String, requested: int, width: float) -> int:
	var size := requested
	if width > 0.0:
		while size > 8 and FONT.get_string_size(value, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x > width:
			size -= 1
	return size

static func gear_effect(id: String) -> String:
	match id:
		"iron_greatsword": return "宽弧重击：减速"
		"ember_staff": return "远程单体：强击退"
		"dusk_twins": return "迅捷连斩：减速击退"
		"rusted_blade": return "白色剑气"
		"moonsteel_blade": return "寒冰：减速"
		"shadowfang": return "暗影：强击退"
		"sunforged_blade": return "圣光：减速与强击退"
		"leather_armor": return "白色护甲闪光"
		"warden_armor": return "蓝色护甲闪光"
		"nightguard": return "紫色护甲闪光"
		"dawnplate": return "金色护甲闪光"
	return ""
