extends RefCounted

# Quest definitions are immutable; progress uses authoritative world state.
const Catalog = preload("res://scripts/inventory/item_catalog.gd")
const DEFINITIONS := [
	{"id":"main_first_camp", "name":"灰烬中的希望", "goal":"清理任意一处森林营地", "metric":"camps", "target":1, "prereq":-1, "gold":20, "xp":18, "dialogue":["暗影侵蚀了幽影森林。", "先清理一处营地，证明你的实力。"]},
	{"id":"main_dungeon_access", "name":"森林的秘密", "goal":"清理两处不同森林营地", "metric":"camps", "target":2, "prereq":0, "gold":35, "xp":30, "dialogue":["遗忘地牢的入口正在苏醒。", "清理两处不同营地，解除入口封印。"]},
	{"id":"main_break_seal", "name":"封印之下", "goal":"清理地牢全部三个房间", "metric":"rooms", "target":3, "prereq":1, "gold":90, "xp":60, "dialogue":["地牢深处藏着侵蚀的源头。", "解除三处房间的守卫，回来报告。"]},
	{"id":"side_hunt", "name":"肃清暗影", "goal":"累计击杀十二只怪物", "metric":"kills", "target":12, "prereq":-1, "gold":35, "xp":24, "dialogue":["镇民需要一条安全的道路。", "讨伐十二只怪物，保护我们的家园。"]},
	{"id":"side_survey", "name":"森林测绘", "goal":"探索三十个不同森林分区", "metric":"visited", "target":30, "prereq":-1, "gold":40, "xp":24, "dialogue":["旧地图已无法指引旅人。", "记录三十处不同区域的路线。"]},
	{"id":"side_gear", "name":"冒险者的武装", "goal":"穿戴蓝色或更高品质装备", "metric":"gear", "target":1, "prereq":-1, "gold":25, "xp":18, "dialogue":["好装备能让你活着回来。", "穿戴一件稀有或更高品质装备。"]}
]
const FINAL_ROW := 6
const FINAL_DEFINITION := {"id":"main_dawn", "name":"破晓之时", "goal":"击败暗影领主并向长老报告", "metric":"boss", "target":1, "prereq":2, "gold":200, "xp":150, "dialogue":["封印已经开启，暗影领主现身。", "击败领主，让灰烬镇迎来黎明。"]}
const LABELS := {"invalid":"无效", "locked":"未解锁", "available":"可接受", "active":"进行中", "ready":"待交付", "claimed":"已完成"}
var definitions: Array = DEFINITIONS.duplicate(true)

func enable_final() -> void:
	if definitions.size() == FINAL_ROW:
		definitions.append(FINAL_DEFINITION.duplicate(true))

func row_valid(row: int) -> bool:
	return row >= 0 and row < definitions.size()

func is_main(row: int) -> bool:
	return row_valid(row) and (row < 3 or row == FINAL_ROW)

var accepted: Dictionary = {}
var claimed: Dictionary = {}

static func valid(row: int) -> bool:
	return row >= 0 and row < DEFINITIONS.size()

static func high_quality_gear(weapon: String, armor: String) -> int:
	for item in [weapon, armor]:
		if Catalog.info(item).get("quality", "") in ["rare", "epic", "legendary"] and Catalog.kind(item) in ["weapon", "armor"]:
			return 1
	return 0

func progress(row: int, metrics: Dictionary) -> int:
	if not row_valid(row): return 0
	var definition: Dictionary = definitions[row]
	if claimed.has(definition["id"]): return int(definition["target"])
	return clampi(int(metrics.get(definition["metric"], 0)), 0, int(definition["target"]))

func status(row: int, metrics: Dictionary) -> String:
	if not row_valid(row): return "invalid"
	var definition: Dictionary = definitions[row]
	var id: String = definition["id"]
	if claimed.has(id): return "claimed"
	var prerequisite: int = definition["prereq"]
	if prerequisite >= 0 and not claimed.has(definitions[prerequisite]["id"]): return "locked"
	if not accepted.has(id): return "available"
	return "ready" if progress(row, metrics) == int(definition["target"]) else "active"

func accept(row: int, metrics: Dictionary) -> bool:
	if status(row, metrics) != "available": return false
	accepted[definitions[row]["id"]] = true
	return true

func claim(row: int, metrics: Dictionary, bag, stats) -> bool:
	if stats.hp <= 0 or status(row, metrics) != "ready": return false
	var definition: Dictionary = definitions[row]
	# Mark claimed before signals from grant_exp; prevents reentrant double credit.
	claimed[definition["id"]] = true
	bag.gold += int(definition["gold"])
	stats.grant_exp(int(definition["xp"]))
	return true

func snapshot(metrics: Dictionary) -> Dictionary:
	var result: Dictionary = {}
	for i in range(definitions.size()):
		var definition: Dictionary = definitions[i]
		result[definition["id"]] = {"status":status(i, metrics), "progress":progress(i, metrics), "target":definition["target"]}
	return result

func main_row() -> int:
	for i in range(definitions.size()):
		if not is_main(i): continue
		if not claimed.has(definitions[i]["id"]): return i
	return -1
