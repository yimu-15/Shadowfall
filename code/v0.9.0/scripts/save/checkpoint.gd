extends RefCounted
const Difficulty = preload("res://scripts/core/difficulty.gd")
const Catalog = preload("res://scripts/inventory/item_catalog.gd")
const Book = preload("res://scripts/quests/quest_book.gd")
const Drop = preload("res://scripts/inventory/loot_drop.gd")
const Enemy = preload("res://scripts/enemy/enemy_base.gd")
const Dungeon = preload("res://scripts/world/dungeon.gd")
const SCENES := {"slime":preload("res://scenes/slime.tscn"),"skeleton":preload("res://scenes/skeleton.tscn"),"archer":preload("res://scenes/archer.tscn"),"elite":preload("res://scenes/elite.tscn"),"boss":preload("res://scenes/boss.tscn")}
const BASE_HP := {"slime":30,"skeleton":48,"archer":24,"elite":90,"boss":600}

static func point(v: Vector2) -> Array:
	return [v.x,v.y]

static func vector(a: Array) -> Vector2:
	return Vector2(float(a[0]),float(a[1]))

static func capture_enemies(nodes: Array) -> Array:
	var result: Array = []
	for e in nodes:
		if not is_instance_valid(e) or e.is_queued_for_deletion() or e.hp <= 0: continue
		var kind: String = e.scene_file_path.get_file().get_basename()
		var row := {"kind":kind,"id":e.enemy_id,"pos":point(e.position),"hp":e.hp,"max_hp":e.max_hp,"rank":int(e.get_meta("encounter_wave",5 if e.has_meta("boss_guard") else 1)),"camp":int(e.get_meta("camp_id",-1)),"room":int(e.get_meta("dungeon_room",-1)),"guard":e.has_meta("boss_guard"),"alerted":e.alerted,"cooldown":e.attack_timer,"slow":e.slow_timer,"sequence":0,"stage":0,"transition":0.0}
		if kind == "elite": row["sequence"] = e.attack_sequence
		if kind == "boss":
			row["sequence"] = e.sequence
			row["stage"] = e.stage
			row["transition"] = e.transition_timer
		result.append(row)
	return result

static func capture_loot(root: Node2D) -> Array:
	var rows: Array = []
	for drop in root.get_children():
		if not drop.claimed and not drop.is_queued_for_deletion():
			rows.append({"id":drop.drop_id,"item":drop.item_id,"gold":drop.gold,"pos":point(drop.position),"blocked":drop.auto_blocked})
	return rows

static func capture(w) -> Dictionary:
	var visited: Array = []
	for cell in w.exploration.visited:
		visited.append([cell.x,cell.y])
	return {"difficulty":w.player.difficulty_id,"player":w.player.stats.snapshot(),"bag":w.inventory.snapshot(),"skills":w.player.progress.snapshot(),"selected_skill":w.player.selected_skill,"cooldowns":w.player.skill_cooldowns.duplicate(),"town_pos":point(w.player.position),"kills":w.kills,"next_enemy":w.next_enemy_id,"next_drop":w.next_drop_id,"rng":[str(w.rng.state),str(w.loot_rng.state),str(w.player.combat_rng.state)],"elapsed":w.adventure_elapsed,"completion":w.completion_snapshot(),"accepted":w.quests.accepted.keys(),"claimed":w.quests.claimed.keys(),"camps":w.exploration.camps.duplicate(true),"visited":visited,"forest_enemies":capture_enemies(w.parked_enemies),"dungeon_built":w.dungeon_built,"rooms":w.dungeon.rooms.duplicate(true),"discovered":w.dungeon.discovered.keys(),"dungeon_enemies":capture_enemies(w.dungeon_parked_enemies),"boss_started":w.boss_started,"boss_defeated":w.boss_defeated,"boss_summoned":w.boss_summoned,"boss_reward":w.boss_reward_drop_id,"town_loot":capture_loot(w.town_loot),"forest_loot":capture_loot(w.forest_loot),"dungeon_loot":capture_loot(w.dungeon_loot)}

static func number(v, low: float, high: float) -> bool:
	return (v is int or v is float) and is_finite(float(v)) and v >= low and v <= high

static func integer(v, low: int, high: int) -> bool:
	return number(v,low,high) and float(v) == floorf(float(v))

static func location(v, town: bool = false) -> bool:
	return v is Array and v.size()==2 and number(v[0],16,464 if town else 944) and number(v[1],50,246 if town else 520)

static func item(v, kind: String = "") -> bool:
	return v is String and (v == "" or (Catalog.valid(v) and (kind == "" or Catalog.kind(v)==kind)))

static func valid(d: Dictionary) -> bool:
	if not Difficulty.valid(d.get("difficulty","normal")): return false
	for k in ["player","bag","skills","completion"]:
		if not d.get(k) is Dictionary: return false
	for k in ["camps","rooms","visited","discovered","accepted","claimed","cooldowns","rng","forest_enemies","dungeon_enemies","town_loot","forest_loot","dungeon_loot"]:
		if not d.get(k) is Array: return false
	for k in ["dungeon_built","boss_started","boss_defeated","boss_summoned"]:
		if not d.get(k) is bool: return false
	for k in ["kills","next_enemy","next_drop"]:
		if not integer(d.get(k),0,1000000000): return false
	if not integer(d.get("boss_reward"),-1,int(d["next_drop"])) or not number(d.get("elapsed"),0,1e10) or not location(d.get("town_pos"),true): return false
	var p: Dictionary = d["player"]
	if not integer(p.get("player_level"),1,100000): return false
	var lv := int(p["player_level"])
	if not integer(p.get("player_hp"),1,100+15*(lv-1)) or not integer(p.get("exp"),0,35+12*(lv-1)) or not number(p.get("mp"),0,60) or not number(p.get("stamina"),0,100): return false
	var b: Dictionary = d["bag"]
	if not integer(b.get("gold"),0,1000000000) or not item(b.get("equipped_weapon"),"weapon") or not item(b.get("equipped_armor"),"armor"): return false
	if not b.get("inventory_items") is Array or not b.get("inventory_quantities") is Array: return false
	if b["inventory_items"].size()!=12 or b["inventory_quantities"].size()!=12: return false
	for i in range(12):
		var id = b["inventory_items"][i]
		if not item(id): return false
		var qty = b["inventory_quantities"][i]
		if not integer(qty,0 if id=="" else 1,5 if id=="health_potion" else (0 if id=="" else 1)): return false
	var s: Dictionary = d["skills"]
	for k in ["skill_unlocked","skill_damage_rank","skill_range_rank"]:
		if not s.get(k) is Array or s[k].size()!=6: return false
	if d["cooldowns"].size()!=6 or not integer(d.get("selected_skill"),0,5): return false
	for i in range(6):
		if not s["skill_unlocked"][i] is bool or (i<2 and not s["skill_unlocked"][i]): return false
		var cap := 3 if s["skill_unlocked"][i] else 0
		if not integer(s["skill_damage_rank"][i],0,cap) or not integer(s["skill_range_rank"][i],0,cap) or not number(d["cooldowns"][i],0,10): return false
	if not s["skill_unlocked"][int(d["selected_skill"])]: return false
	if d["rng"].size()!=3: return false
	for value in d["rng"]:
		if not value is String or not value.is_valid_int(): return false
		var digits: String = value.substr(1) if value.begins_with("-") else value
		var limit := "9223372036854775808" if value.begins_with("-") else "9223372036854775807"
		if digits.length()>19 or (digits.length()==19 and digits>limit): return false
		if str(value.to_int())!=value: return false
	if d["camps"].size()!=4 or d["rooms"].size()!=3: return false
	var cleared := 0
	var distinct := 0
	for c in d["camps"]:
		if not c is Dictionary or c.get("phase") not in ["dormant","active","cleared"] or not c.get("discovered") is bool or not c.get("opened") is bool: return false
		if not integer(c.get("clears"),0,100000) or not integer(c.get("remaining"),0,4) or not number(c.get("timer"),0,18): return false
		if (c["phase"]=="active") != (c["remaining"]>0) or (c["opened"] and c["clears"]==0) or (c["phase"]=="cleared" and c["clears"]==0): return false
		if c["clears"]>0: distinct+=1
	for r in d["rooms"]:
		if not r is Dictionary or r.get("phase") not in ["dormant","active","cleared"] or not r.get("opened") is bool or not integer(r.get("remaining"),0,4): return false
		if (r["phase"]=="active") != (r["remaining"]>0) or (r["opened"] and r["phase"]!="cleared"): return false
		if r["phase"]=="cleared":
			cleared+=1
	for i in range(3):
		if i<cleared and d["rooms"][i]["phase"]!="cleared": return false
		if i>cleared and d["rooms"][i]["phase"]!="dormant": return false
	if d["dungeon_built"] and distinct<2: return false
	if not d["dungeon_built"] and (cleared>0 or not d["dungeon_enemies"].is_empty() or not d["dungeon_loot"].is_empty() or not d["discovered"].is_empty()): return false
	if d["boss_started"] and (cleared!=3 or not d["dungeon_built"]): return false
	if d["boss_summoned"] and not d["boss_started"]: return false
	if d["boss_defeated"] and (not d["boss_started"] or not d["boss_summoned"] or d["boss_reward"]<1): return false
	if not d["boss_defeated"] and d["boss_reward"]!=-1: return false
	var seen := {}
	for cell in d["visited"]:
		if not cell is Array or cell.size()!=2 or not integer(cell[0],0,14) or not integer(cell[1],0,7): return false
		var key := Vector2i(int(cell[0]),int(cell[1]))
		if seen.has(key): return false
		seen[key]=true
	seen.clear()
	for room in d["discovered"]:
		if not integer(room,0,2) or seen.has(int(room)): return false
		seen[int(room)]=true
	var quest_ids: Array = []
	for q in Book.DEFINITIONS: quest_ids.append(q["id"])
	quest_ids.append(Book.FINAL_DEFINITION["id"])
	for key in ["accepted","claimed"]:
		seen.clear()
		for q in d[key]:
			if q not in quest_ids or seen.has(q): return false
			seen[q]=true
	for q in d["claimed"]:
		if q not in d["accepted"]: return false
	for i in [1,2,6]:
		var pre: int = 2 if int(i)==6 else int(i)-1
		if quest_ids[i] in d["accepted"] and quest_ids[pre] not in d["claimed"]: return false
	if ("main_dawn" in d["claimed"]) != (not d["completion"].is_empty()): return false
	if "main_dawn" in d["claimed"] and not d["boss_defeated"]: return false
	if not d["completion"].is_empty():
		for k in ["elapsed_seconds","level","kills","gold","camps","rooms","visited","exploration_percent","quests_claimed","quests_total"]:
			if not integer(d["completion"].get(k),0,1000000000): return false
		if d["completion"].get("boss_defeated") != true: return false
	var camps := [0,0,0,0]
	var rooms := [0,0,0]
	var boss_count := 0
	var guard_count := 0
	seen.clear()
	for key in ["forest_enemies","dungeon_enemies"]:
		for e in d[key]:
			if not e is Dictionary or not SCENES.has(e.get("kind")) or not integer(e.get("id"),1,int(d["next_enemy"])) or not location(e.get("pos")): return false
			if seen.has(int(e["id"])): return false
			seen[int(e["id"])]=true
			if not integer(e.get("rank"),1,100004) or not integer(e.get("camp"),-1,3) or not integer(e.get("room"),-1,2) or not e.get("guard") is bool or not e.get("alerted") is bool: return false
			var maximum := 600 if e["kind"]=="boss" else roundi(float(BASE_HP[e["kind"]])*(1.0+0.15*(int(e["rank"])-1)))
			if e.get("max_hp")!=maximum or not integer(e.get("hp"),1,maximum) or not number(e.get("cooldown"),0,10) or not number(e.get("slow"),0,10) or not integer(e.get("sequence"),0,1000000000) or not number(e.get("transition"),0,0.9): return false
			if key=="forest_enemies":
				if e["camp"]<0 or e["room"]!=-1 or e["guard"] or e["kind"]=="boss": return false
				camps[int(e["camp"])]+=1
			elif e["kind"]=="boss":
				if e["guard"] or e["camp"]!=-1 or e["room"]!=-1 or not integer(e.get("stage"),1,3): return false
				var stage := int(e["stage"])
				if stage != (1 if e["hp"]>420 else (2 if e["hp"]>210 else 3)): return false
				if (stage==3)!=d["boss_summoned"]: return false
				boss_count+=1
			elif e["guard"]:
				if e["kind"]!="skeleton" or not d["boss_summoned"] or d["boss_defeated"]: return false
				guard_count+=1
			else:
				if e["room"]<0 or e["camp"]!=-1: return false
				rooms[int(e["room"])]+=1
	for i in range(4):
		if camps[i]!=d["camps"][i]["remaining"]: return false
	for i in range(3):
		if rooms[i]!=d["rooms"][i]["remaining"]: return false
	if boss_count!=(1 if d["boss_started"] and not d["boss_defeated"] else 0) or guard_count>2 or (guard_count>0 and boss_count!=1): return false
	seen.clear()
	for key in ["town_loot","forest_loot","dungeon_loot"]:
		for row in d[key]:
			if not row is Dictionary or not integer(row.get("id"),1,int(d["next_drop"])) or not item(row.get("item")) or not integer(row.get("gold"),0,1000000000) or not location(row.get("pos"),key=="town_loot") or not row.get("blocked") is bool: return false
			if seen.has(int(row["id"])) or (row["item"]=="" and row["gold"]==0): return false
			seen[int(row["id"])]=true
	return true

static func restore_enemies(w, rows: Array) -> void:
	for row in rows:
		var scene: PackedScene = SCENES[row["kind"]]
		var e = scene.instantiate()
		e.enemy_id = int(row["id"])
		e.polished = w.presentation_mode
		e.target = w.player
		e.navigation = w.navigation
		e.position = vector(row["pos"])
		if row["camp"]>=0: e.set_meta("camp_id",int(row["camp"]))
		if row["room"]>=0: e.set_meta("dungeon_room",int(row["room"]))
		if row["guard"]: e.set_meta("boss_guard",true)
		if row["kind"]!="boss" and not row["guard"]: e.set_meta("encounter_wave",int(row["rank"]))
		e.died.connect(w._on_enemy_died)
		e.damaged.connect(w._on_enemy_damaged)
		if row["kind"]=="boss":
			w.boss_actor = e
			e.stage_changed.connect(w._on_boss_stage)
		w.actors.add_child(e)
		if row["kind"]!="boss": e.scale_for_wave(int(row["rank"]))
		e.hp = int(row["hp"])
		e.alerted = row["alerted"]
		e.attack_timer = float(row["cooldown"])
		e.slow_timer = float(row["slow"])
		# New process: cancel pending windup/hurt/knockback and recalculate route.
		e.state = Enemy.State.IDLE
		if row["kind"]=="elite": e.attack_sequence = int(row["sequence"])
		if row["kind"]=="boss":
			e.stage = int(row["stage"])
			e.sequence = int(row["sequence"])
			e.transition_timer = float(row["transition"])
		w.remaining += 1

static func restore_loot(root: Node2D, rows: Array) -> void:
	for row in rows:
		var drop = Drop.new()
		drop.configure(int(row["id"]),row["item"],int(row["gold"]))
		drop.position = vector(row["pos"])
		drop.auto_blocked = row["blocked"]
		root.add_child(drop)

static func restore(w, d: Dictionary) -> bool:
	# Only apply to a fresh ending-adventure instance; validation precedes mutation.
	if not valid(d) or not w.in_town or w.kills!=0 or w.next_enemy_id!=0 or w.next_drop_id!=0 or w.dungeon_built or w.gateway.enabled: return false
	var p: Dictionary = d["player"]
	var b: Dictionary = d["bag"]
	var s: Dictionary = d["skills"]
	w.player.difficulty_id = str(d.get("difficulty","normal"))
	var stats = w.player.stats
	stats.level = int(p["player_level"])
	stats.max_hp = 100+15*(stats.level-1)
	stats.damage = 12+3*(stats.level-1)
	stats.hp = int(p["player_hp"])
	stats.exp = int(p["exp"])
	stats.mp = float(p["mp"])
	stats.stamina = float(p["stamina"])
	w.inventory.gold = int(b["gold"])
	w.inventory.weapon = b["equipped_weapon"]
	w.inventory.armor = b["equipped_armor"]
	w.inventory.slots.assign(b["inventory_items"])
	for i in range(12):
		if w.inventory.slots[i]=="health_potion" and b["inventory_quantities"][i]>1:
			w.inventory.potion_extra[i] = int(b["inventory_quantities"][i])-1
	w._sync_gear()
	for i in range(6):
		w.player.progress.unlocked[i] = s["skill_unlocked"][i]
		w.player.progress.damage_rank[i] = int(s["skill_damage_rank"][i])
		w.player.progress.range_rank[i] = int(s["skill_range_rank"][i])
		w.player.skill_cooldowns[i] = float(d["cooldowns"][i])
	w.player.selected_skill = int(d["selected_skill"])
	w.kills = int(d["kills"])
	w.hud.kills = w.kills
	w.next_enemy_id = int(d["next_enemy"])
	w.next_drop_id = int(d["next_drop"])
	w.adventure_elapsed = float(d["elapsed"])
	w._completion = d["completion"].duplicate(true)
	for key in w._completion:
		if key!="boss_defeated": w._completion[key]=int(w._completion[key])
	for q in d["accepted"]: w.quests.accepted[q] = true
	for q in d["claimed"]: w.quests.claimed[q] = true
	for i in range(4):
		var c: Dictionary = d["camps"][i].duplicate(true)
		c["remaining"] = int(c["remaining"])
		c["clears"] = int(c["clears"])
		w.exploration.camps[i] = c
		w.exploration.completed += int(c["clears"])
	w.wave = w.exploration.completed+1
	w.hud.wave = w.wave
	for cell in d["visited"]: w.exploration.visited[Vector2i(int(cell[0]),int(cell[1]))] = true
	w.boss_started = d["boss_started"]
	w.boss_defeated = d["boss_defeated"]
	w.boss_summoned = d["boss_summoned"]
	w.boss_reward_drop_id = int(d["boss_reward"])
	w._enter_region(false,Vector2(72,149))
	restore_enemies(w,d["forest_enemies"])
	if d["dungeon_built"]:
		w._switch_dungeon(true)
		for i in range(3):
			var room: Dictionary = d["rooms"][i].duplicate(true)
			room["remaining"] = int(room["remaining"])
			w.dungeon.rooms[i] = room
			if i<2 and room["phase"]=="cleared":
				var gate: Node = w.dungeon_gates[i]
				w.get_node("Walls").remove_child(gate)
				gate.queue_free()
				w.dungeon_gates[i] = null
		w.dungeon_navigation.configure(w.dungeon.collision_rects(),Dungeon.WALKABLE,Dungeon.GRID)
		for i in d["discovered"]: w.dungeon.discovered[int(i)] = true
		restore_enemies(w,d["dungeon_enemies"])
		w._switch_dungeon(false)
	w._enter_region(true,vector(d["town_pos"]))
	w.dungeon.forest_unlocked = w.dungeon_unlocked()
	w.dungeon.boss_status = "暗影领主已击败" if w.boss_defeated else ("暗影领主已苏醒" if w.boss_started else "")
	restore_loot(w.town_loot,d["town_loot"])
	restore_loot(w.forest_loot,d["forest_loot"])
	restore_loot(w.dungeon_loot,d["dungeon_loot"])
	w.rng.state = str(d["rng"][0]).to_int()
	w.loot_rng.state = str(d["rng"][1]).to_int()
	w.player.combat_rng.state = str(d["rng"][2]).to_int()
	stats.changed.emit()
	w.hud.message("存档已恢复，继续冒险")
	return true
