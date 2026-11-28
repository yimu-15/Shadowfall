extends Node2D

const InputSetup = preload("res://scripts/core/input_setup.gd")
const SlimeScene = preload("res://scenes/slime.tscn")
const SkeletonScene = preload("res://scenes/skeleton.tscn")
const ArcherScene = preload("res://scenes/archer.tscn")
const EliteScene = preload("res://scenes/elite.tscn")
const Navigation = preload("res://scripts/navigation/forest_navigation.gd")
const Obstacle = preload("res://scripts/world/forest_obstacle.gd")
const OBSTACLES: Array[Rect2] = [Rect2(148, 74, 24, 48), Rect2(305, 182, 30, 34), Rect2(88, 146, 24, 28)]
var navigation = Navigation.new()
const TownLayout = preload("res://scripts/world/town_layout.gd")
@export var adventure_mode := false
@export var exploration_mode := false
@export var dungeon_mode := false
@export var quest_mode := false
@export var expanded_gear_mode := false
@export var presentation_mode := false
@export var boss_mode := false
@export var ending_mode := false
var adventure_elapsed := 0.0
var _completion: Dictionary = {}
const BossScene = preload("res://scenes/boss.tscn")
const BOSS_SPAWN := Vector2(800,240)
var boss_actor
var boss_started := false
var boss_defeated := false
var boss_summoned := false
var boss_reward_drop_id := -1
const SoundBank = preload("res://scripts/presentation/sound_bank.gd")
var sound_bank
const QuestBook = preload("res://scripts/quests/quest_book.gd")
const ELDER := Vector2(240, 108)
var quests = QuestBook.new()
var quest_row := 0
const Dungeon = preload("res://scripts/world/dungeon.gd")
var dungeon
var in_dungeon := false
var forest_navigation_saved
var dungeon_navigation = Navigation.new()
var dungeon_loot: Node2D
var dungeon_parked_enemies: Array[Node] = []
var dungeon_parked_walls: Array[Node] = []
var dungeon_forest_enemies: Array[Node] = []
var dungeon_forest_walls: Array[Node] = []
var dungeon_gates: Array[Node] = []
var forest_remaining_saved := 0
var dungeon_remaining_saved := 0
var dungeon_built := false
const Exploration = preload("res://scripts/world/exploration.gd")
var exploration
var town_walls: Array[Node] = []
var in_town := false
var town_layout
var town_navigation = Navigation.new()
var forest_loot: Node2D
var town_loot: Node2D
var parked_enemies: Array[Node] = []
var parked_obstacles: Array[Node] = []
const INTERACT_RADIUS := 30.0
const TOWN_GATE := Vector2(432, 149)
const FOREST_GATE := Vector2(36, 149)
const MERCHANT := Vector2(105, 107)
const MENTOR := Vector2(375, 107)
const REST := Vector2(240, 205)
const PlayerScript = preload("res://scripts/player/player.gd")
const Progress = preload("res://scripts/combat/skill_progress.gd")
const Shop = preload("res://scripts/inventory/shop.gd")
const Inventory = preload("res://scripts/inventory/inventory.gd")
const Zh = preload("res://scripts/ui/zh_cn.gd")
const Catalog = preload("res://scripts/inventory/item_catalog.gd")
const LootDrop = preload("res://scripts/inventory/loot_drop.gd")
const LOOT_SEED := 1731
const PICKUP_RADIUS := 26.0
const RUN_SEED := 1729
const COMBAT_SEED := 1730
const SPAWN_POINTS := [Vector2(79, 89), Vector2(401, 89), Vector2(79, 211), Vector2(401, 211)]

@onready var player = $Actors/Player
@onready var actors: Node2D = $Actors
@onready var hud = $HUD/HUDControl
@onready var feedback = $Feedback
@onready var gateway = $ResearchGateway
@onready var loot_root: Node2D = $Loot
var inventory = Inventory.new()
var loot_rng := RandomNumberGenerator.new()
enum PanelMode { BAG, BUY, SELL, SKILLS, QUESTS, ENDING }
var skill_row := 0
var panel: PanelMode = PanelMode.BAG
var shop_row := 0
var selected_slot := 0
var next_drop_id := 0
var highlighted_drop: Node2D
var rng := RandomNumberGenerator.new()
var wave := 1
var kills := 0
var remaining := 0
var wave_delay := -1.0
var next_enemy_id := 0
var active_attack_id := 0
var active_skill_id := 0
var ended := false
var smoke_mode := false

func _ready() -> void:
	InputSetup.install()
	if ending_mode:
		quests.enable_final()
	if presentation_mode:
		player.polished = true
		hud.polished = true
		feedback.polished = true
		feedback.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
		hud.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
		sound_bank = SoundBank.new()
		sound_bank.name = "SoundBank"
		add_child(sound_bank)
	if expanded_gear_mode:
		inventory.enable_expanded()
		player.enable_expanded()
	rng.seed = RUN_SEED
	loot_rng.seed = LOOT_SEED
	player.combat_rng.seed = COMBAT_SEED
	feedback.camera = $WorldCamera
	if exploration_mode:
		$Ground.build(RUN_SEED, 60, 34, presentation_mode)
		_build_large_walls()
		exploration = Exploration.new()
		if presentation_mode:
			exploration.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
		add_child(exploration)
		move_child(exploration, $Ground.get_index() + 1)
		for i in range(Exploration.OBSTACLES.size()):
			var obstacle = Obstacle.new()
			obstacle.polished = presentation_mode
			obstacle.configure(Exploration.OBSTACLES[i], i % 3)
			$Walls.add_child(obstacle)
		navigation.configure(Exploration.OBSTACLES, Exploration.WALKABLE, Exploration.GRID)
	else:
		$Ground.build(RUN_SEED, 30, 17, presentation_mode)
		_build_walls()
		_build_obstacles()
	hud.stats = player.stats
	hud.player = player
	hud.world = self
	player.stats.leveled.connect(_on_level)
	player.damaged.connect(_on_player_damaged)
	player.died.connect(_on_player_died)
	player.attack_started.connect(_on_attack_started)
	player.attack_finished.connect(_on_attack_finished)
	player.roll_started.connect(_on_roll_started)
	player.skill_started.connect(_on_skill_started)
	player.skill_finished.connect(_on_skill_finished)
	if not exploration_mode:
		_spawn_wave()
	forest_loot = loot_root
	if adventure_mode:
		town_layout = TownLayout.new()
		town_layout.show_elder = quest_mode
		town_layout.polished = presentation_mode
		if presentation_mode:
			town_layout.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
		add_child(town_layout)
		move_child(town_layout, 1)
		town_navigation.configure(TownLayout.BUILDINGS)
		town_loot = Node2D.new()
		town_loot.name = "TownLoot"
		add_child(town_loot)
		move_child(town_loot, actors.get_index())
		_enter_region(true, Vector2(240, 149))
	if dungeon_mode:
		dungeon = Dungeon.new()
		dungeon.polished = presentation_mode
		if presentation_mode:
			dungeon.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
		add_child(dungeon)
		move_child(dungeon, $Ground.get_index() + 1)
		dungeon.hide()
		dungeon_loot = Node2D.new()
		dungeon_loot.name = "DungeonLoot"
		add_child(dungeon_loot)
		move_child(dungeon_loot, actors.get_index())
		dungeon_loot.hide()

func _physics_process(delta: float) -> void:
	if not smoke_mode:
		advance_adventure_clock(delta)
	if presentation_mode and not smoke_mode:
		_handle_sound_input()
	if not smoke_mode and Input.is_action_just_pressed(&"restart_run"):
		get_tree().reload_current_scene()
		return
	if not smoke_mode and not ended:
		_handle_inventory_input()
		collect_nearby_loot()
		_update_loot_highlight()
	if exploration_mode and not smoke_mode and not ended and not in_town:
		if Input.is_action_just_pressed(&"map_toggle") and not player.inventory_open:
			if in_dungeon:
				dungeon.show_map = not dungeon.show_map
			else:
				exploration.show_map = not exploration.show_map
		if in_dungeon:
			tick_dungeon(delta)
		else:
			tick_exploration(delta)
	if not exploration_mode and not in_town and not ended and wave_delay >= 0.0:
		wave_delay -= delta
		if wave_delay <= 0.0:
			wave_delay = -1.0
			wave += 1
			_spawn_wave()

func _process(_delta: float) -> void:
	if exploration_mode:
		update_exploration_camera()

func update_exploration_camera() -> void:
	$WorldCamera.position = Vector2(240, 135) if in_town else player.global_position.clamp(Vector2(240, 135), Exploration.SIZE - Vector2(240, 135))

func _build_large_walls() -> void:
	_add_wall(Vector2(8, 285), Vector2(16, 470))
	_add_wall(Vector2(952, 285), Vector2(16, 470))
	_add_wall(Vector2(480, 47), Vector2(960, 6))
	_add_wall(Vector2(480, 523), Vector2(960, 6))

func _build_walls() -> void:
	_add_wall(Vector2(8, 148), Vector2(16, 204))
	_add_wall(Vector2(472, 148), Vector2(16, 204))
	_add_wall(Vector2(240, 47), Vector2(480, 6))
	_add_wall(Vector2(240, 249), Vector2(480, 6))

func _add_wall(at: Vector2, dimensions: Vector2) -> void:
	var body := StaticBody2D.new()
	body.position = at
	body.collision_layer = 1
	body.collision_mask = 0
	var shape := RectangleShape2D.new()
	shape.size = dimensions
	var collision := CollisionShape2D.new()
	collision.shape = shape
	body.add_child(collision)
	$Walls.add_child(body)

func _build_obstacles() -> void:
	for i in range(OBSTACLES.size()):
		var obstacle = Obstacle.new()
		obstacle.polished = presentation_mode
		obstacle.configure(OBSTACLES[i], i)
		$Walls.add_child(obstacle)
	navigation.configure(OBSTACLES)

func _spawn_wave() -> void:
	remaining = SPAWN_POINTS.size()
	hud.wave = wave
	var occupied: Array[Vector2] = []
	for i in range(SPAWN_POINTS.size()):
		var spawn: Vector2 = SPAWN_POINTS[i] + Vector2(rng.randi_range(-8, 8), rng.randi_range(-5, 5))
		# Keep RNG consumption unchanged; choose a deterministic safe fallback.
		if not _spawn_clear(spawn, occupied):
			for candidate: Vector2 in SPAWN_POINTS + [Vector2(200, 85), Vector2(280, 85), Vector2(200, 215), Vector2(280, 215)]:
				if _spawn_clear(candidate, occupied):
					spawn = candidate
					break
		occupied.append(spawn)
		var enemy_scene: PackedScene = SlimeScene
		if wave >= 2:
			if i == 1:
				enemy_scene = SkeletonScene
			elif i == 3:
				enemy_scene = ArcherScene
			elif wave >= 3 and i == 2:
				enemy_scene = EliteScene
		var enemy = enemy_scene.instantiate()
		next_enemy_id += 1
		enemy.enemy_id = next_enemy_id
		enemy.polished = presentation_mode
		enemy.target = player
		enemy.navigation = navigation
		enemy.position = spawn
		enemy.died.connect(_on_enemy_died)
		enemy.damaged.connect(_on_enemy_damaged)
		actors.add_child(enemy)
		enemy.scale_for_wave(wave)
	if wave == 1:
		hud.message("第 %d 波 - 猎杀史莱姆" % wave)
	elif wave == 2:
		hud.message("第 %d 波 - 混合怪物" % wave)
	else:
		hud.message("第 %d 波 - 暗影守卫出现" % wave)

func _spawn_clear(point: Vector2, occupied: Array[Vector2]) -> bool:
	if not navigation.center_clear(point, 10.0) or point.distance_squared_to(player.global_position) < 1600.0:
		return false
	for other in occupied:
		if other.distance_squared_to(point) < 400.0:
			return false
	return true

func _on_enemy_damaged(enemy, amount: int, critical: bool) -> void:
	_play_sound("critical" if critical else "hit")
	var label := "暴击 %d" % amount if critical else str(amount)
	feedback.pop(enemy.global_position, label, Color("ffbe65") if critical else Color("f3e1a5"))
	feedback.shake(3.0 if critical else 1.5)
	if not enemy.hit_weapon.is_empty():
		feedback.gear_hit(enemy.global_position, Catalog.color(enemy.hit_weapon), str(Catalog.info(enemy.hit_weapon).get("quality", "")))
	enemy.hit_weapon = ""

func _on_enemy_died(enemy, xp: int) -> void:
	if boss_mode and is_instance_valid(boss_actor) and enemy == boss_actor:
		_finish_boss(enemy, xp)
		return
	if boss_mode and enemy.has_meta("boss_guard"):
		remaining = maxi(0,remaining-1)
		kills += 1
		hud.kills = kills
		_play_sound("enemy_down")
		feedback.burst(enemy.global_position)
		return
	_play_sound("enemy_down")
	kills += 1
	remaining -= 1
	hud.kills = kills
	feedback.burst(enemy.global_position)
	feedback.pop(enemy.global_position + Vector2(0, -9), "经验 +%d" % xp, Color("c0e996"))
	player.stats.grant_exp(xp)
	if not ended:
		var reward := Catalog.roll_drop(kills, loot_rng, expanded_gear_mode)
		reward["gold"] = int(reward["gold"]) + maxi(0, int(enemy.get_meta("encounter_wave", wave)) - 1)
		spawn_loot(enemy.global_position, str(reward["item_id"]), int(reward["gold"]))
	if in_dungeon:
		_on_dungeon_enemy_died(enemy)
		return
	if exploration_mode:
		_on_camp_enemy_died(enemy)
		return
	if remaining == 0 and not ended:
		wave_delay = 1.5
		hud.message("本波怪物已清除！")

func _on_level(new_level: int) -> void:
	_play_sound("level")
	feedback.burst(player.global_position)
	feedback.pop(player.global_position, "升级！", Color("f3d780"))
	hud.message("升至 %d 级 - 生命已恢复" % new_level)

func _on_player_damaged(amount: int) -> void:
	_play_sound("hurt")
	feedback.pop(player.global_position, "-%d" % amount, Color("ff9292"))
	feedback.shake(2.5)

func _on_player_died() -> void:
	_play_sound("defeat")
	ended = true
	player.inventory_open = false
	panel = PanelMode.BAG
	hud.game_over = true
	for bolt in get_tree().get_nodes_in_group(&"projectiles"):
		bolt.spent = true
		bolt.hide()
		bolt.queue_free()

func _on_attack_started(aim: Vector2) -> void:
	_play_sound("swing")
	active_attack_id = gateway.begin_action("attack", {"aim_x": aim.x, "aim_y": aim.y})

func _on_attack_finished(hits: int) -> void:
	if gateway.enabled:
		var snapshot: Dictionary = state_snapshot()
		snapshot["hit_count"] = hits
		snapshot["kills"] = kills
		gateway.record_truth(active_attack_id, hits > 0, snapshot)

func _on_roll_started(direction: Vector2) -> void:
	_play_sound("roll")
	var action_id: int = gateway.begin_action("roll", {"direction_x": direction.x, "direction_y": direction.y})
	if gateway.enabled:
		# A successful roll means the state transition and stamina debit committed,
		# not that the player dodged a particular enemy or travelled a distance.
		gateway.record_truth(action_id, true, state_snapshot())

func _on_skill_started(slot: int, aim: Vector2) -> void:
	active_skill_id = gateway.begin_action("cast_skill", {"slot": slot + 1, "aim_x": aim.x, "aim_y": aim.y})

func _on_skill_finished(slot: int, hits: int) -> void:
	if slot >= 0 and slot < SoundBank.SKILL_CUES.size():
		_play_sound(SoundBank.SKILL_CUES[slot])
	feedback.pop(player.global_position, Progress.NAMES[slot], Catalog.color(inventory.weapon) if not inventory.weapon.is_empty() else Color("9fe4ff"))
	if gateway.enabled:
		var snapshot: Dictionary = state_snapshot()
		snapshot["skill_slot"] = slot + 1
		snapshot["immediate_hit_count"] = hits
		snapshot["skill_cooldown"] = player.skill_cooldowns[slot]
		gateway.record_truth(active_skill_id, true, snapshot)

# Loot objects never occupy a collision layer. Range checks use actual world positions.
func spawn_loot(at: Vector2, item_id: String, amount: int):
	next_drop_id += 1
	var drop = LootDrop.new()
	drop.configure(next_drop_id, item_id, amount)
	drop.position = loot_root.to_local(at)
	loot_root.add_child(drop)
	return drop

func nearest_loot():
	var best = null
	var best_distance := PICKUP_RADIUS * PICKUP_RADIUS
	for drop in loot_root.get_children():
		if drop.claimed or drop.is_queued_for_deletion() or not active_navigation().line_clear(player.global_position, drop.global_position):
			continue
		var distance: float = player.global_position.distance_squared_to(drop.global_position)
		if distance <= best_distance and (best == null or distance < best_distance or (distance == best_distance and drop.drop_id < best.drop_id)):
			best = drop
			best_distance = distance
	return best

func _update_loot_highlight() -> void:
	var candidate = nearest_loot()
	if is_instance_valid(highlighted_drop) and highlighted_drop != candidate:
		highlighted_drop.highlighted = false
		highlighted_drop.queue_redraw()
	highlighted_drop = candidate
	if is_instance_valid(candidate) and not candidate.auto_blocked:
		candidate.highlighted = true
		candidate.queue_redraw()

func state_snapshot() -> Dictionary:
	var snapshot: Dictionary = player.stats.snapshot()
	snapshot.merge(inventory.snapshot(), true)
	snapshot.merge(player.progress.snapshot(), true)
	snapshot["region_id"] = "town" if in_town else ("dungeon" if in_dungeon else "forest")
	if dungeon_mode:
		snapshot["dungeon"] = dungeon.snapshot()
	if exploration_mode:
		snapshot["exploration"] = exploration.snapshot()
	if quest_mode:
		snapshot["quests"] = quests.snapshot(quest_metrics())
	if boss_mode:
		snapshot["boss"] = boss_snapshot()
	if ending_mode:
		snapshot["completion"] = completion_snapshot()
	return snapshot

func _ready_for_item() -> bool:
	return not ended and player.alive and player.action == PlayerScript.Action.READY

func _item_truth(id: int, ok: bool) -> void:
	if gateway.enabled:
		gateway.record_truth(id, ok, state_snapshot())

func try_pickup() -> bool:
	var id: int = gateway.begin_action("pickup", {})
	var drop = nearest_loot() if _ready_for_item() and not player.inventory_open else null
	var ok := false
	if is_instance_valid(drop):
		ok = drop.claim(inventory)
		if ok:
			if drop.gold > 0:
				feedback.pop(player.global_position, "金币 +%d" % drop.gold, Color("e7bb58"))
			hud.message("已拾取金币" if drop.item_id.is_empty() else Zh.item_name(drop.item_id))
		else:
			hud.message("背包已满，战利品保留")
	else:
		hud.message("附近无战利品或角色忙碌")
	_item_truth(id, ok)
	return ok

func _sync_gear() -> void:
	player.stats.equipment_attack = Catalog.bonus(inventory.weapon)
	player.stats.defense = Catalog.bonus(inventory.armor)
	player.weapon_id = inventory.weapon
	player.armor_id = inventory.armor

func try_equip(index: int) -> bool:
	var id: int = gateway.begin_action("equip", {"slot": index})
	var ok: bool = _ready_for_item() and inventory.equip(index)
	if ok:
		_sync_gear()
		_play_sound("confirm")
		hud.message("装备已穿戴")
	else:
		hud.message("无法穿戴装备")
	_item_truth(id, ok)
	return ok

func try_unequip(kind: String) -> bool:
	var id: int = gateway.begin_action("unequip", {"equipment_slot": kind})
	var ok: bool = _ready_for_item() and inventory.unequip(kind)
	if ok:
		_sync_gear()
		_play_sound("confirm")
		hud.message("装备已卸下")
	else:
		hud.message("无法卸下装备")
	_item_truth(id, ok)
	return ok

func try_potion(index: int = -1, quick: bool = false) -> bool:
	var id: int = gateway.begin_action("use_potion", {"quick": quick, "slot": index})
	var actual_index: int = inventory.potion_slot() if quick else index
	var before: int = player.stats.hp
	var ok: bool = _ready_for_item() and inventory.use_potion(actual_index, player.stats)
	if ok:
		_play_sound("confirm")
		feedback.pop(player.global_position, "生命 +%d" % (player.stats.hp - before), Color("9de5a4"))
		hud.message("已使用生命药水")
	else:
		hud.message("无法使用药水")
	_item_truth(id, ok)
	return ok

func _trade_truth(id: int, ok: bool, item_id: String, gold_before: int, dropped_id: int = -1) -> void:
	if gateway.enabled:
		var snapshot: Dictionary = state_snapshot()
		snapshot["transaction_item_id"] = item_id
		snapshot["gold_delta"] = inventory.gold - gold_before
		snapshot["created_drop_id"] = dropped_id
		gateway.record_truth(id, ok, snapshot)

# Shop is a temporary always-accessible merchant panel. Future NPCs can gate it.
func try_buy(row: int) -> bool:
	var id: int = gateway.begin_action("buy", {"shop_row": row})
	var gold_before: int = inventory.gold
	var item_id := Shop.item_at(row, inventory.expanded)
	var cost := Shop.buy_price(item_id)
	var ok := false
	if not _ready_for_item() or not player.inventory_open or panel != PanelMode.BUY or not merchant_available():
		hud.message("请在购买面板中交易，且角色须就绪")
	elif cost <= 0:
		hud.message("商品无效")
	elif not inventory.can_accept(item_id):
		hud.message("背包已满，购买失败")
	elif inventory.gold < cost:
		hud.message("金币不足")
	else:
		ok = Shop.buy(inventory, row)
		hud.message("已购买 %s -%d金币" % [Zh.item_name(item_id), cost] if ok else "购买失败")
	if ok:
		_play_sound("confirm")
	_trade_truth(id, ok, item_id, gold_before)
	return ok

func try_sell(index: int) -> bool:
	var id: int = gateway.begin_action("sell", {"slot": index})
	var gold_before: int = inventory.gold
	var item_id: String = inventory.slots[index] if inventory.valid_slot(index) else ""
	var value := Shop.sell_price(item_id)
	var ok := false
	if not _ready_for_item() or not player.inventory_open or (panel != PanelMode.BAG and panel != PanelMode.SELL) or not merchant_available():
		hud.message("请在背包或出售面板中交易，且角色须就绪")
	elif value <= 0:
		hud.message("没有可出售的物品")
	else:
		ok = Shop.sell(inventory, index)
		hud.message("已出售 %s +%d金币" % [Zh.item_name(item_id), value] if ok else "出售失败")
	if ok:
		_play_sound("confirm")
	_trade_truth(id, ok, item_id, gold_before)
	return ok

func try_drop(index: int) -> bool:
	var id: int = gateway.begin_action("drop_item", {"slot": index})
	var gold_before: int = inventory.gold
	var dropped_id := -1
	var item_id: String = inventory.slots[index] if inventory.valid_slot(index) else ""
	var ok := false
	if _ready_for_item() and player.inventory_open and panel == PanelMode.BAG and Catalog.valid(item_id):
		# Spawn a recoverable bundle, not a new gold reward.
		var drop = spawn_loot(player.global_position, item_id, 0)
		drop.auto_blocked = true
		dropped_id = drop.drop_id
		inventory.remove_one(index)
		ok = true
		hud.message("已丢下 %s，可重新拾取" % Zh.item_name(item_id))
	else:
		hud.message("无法丢弃物品")
	_trade_truth(id, ok, item_id, gold_before, dropped_id)
	return ok

func move_panel_selection(step: int) -> void:
	if not player.inventory_open or panel == PanelMode.ENDING:
		return
	if panel == PanelMode.BUY:
		shop_row = posmod(shop_row + step, Shop.count(inventory.expanded))
	elif panel == PanelMode.SKILLS:
		skill_row = posmod(skill_row + step, player.progress.row_count())
	elif panel == PanelMode.QUESTS:
		quest_row = posmod(quest_row + step, quests.definitions.size())
	else:
		selected_slot = posmod(selected_slot + step, inventory.slots.size())

func try_skill_purchase(row: int) -> bool:
	var id: int = gateway.begin_action("skill_purchase", {"row": row})
	var gold_before: int = inventory.gold
	var ok: bool = _ready_for_item() and player.inventory_open and panel == PanelMode.SKILLS and mentor_available() and player.progress.purchase(row, inventory)
	if ok:
		_play_sound("confirm")
	hud.message("技能强化成功" if ok else "金币不足、已满级或技能未解锁")
	if gateway.enabled:
		var snapshot: Dictionary = state_snapshot()
		snapshot["gold_delta"] = inventory.gold - gold_before
		gateway.record_truth(id, ok, snapshot)
	return ok

func _handle_inventory_input() -> void:
	if ending_mode and player.inventory_open and panel == PanelMode.ENDING:
		if Input.is_action_just_pressed(&"ending_view") or Input.is_action_just_pressed(&"bag_use") or Input.is_action_just_pressed(&"bag") or Input.is_action_just_pressed(&"interact") or Input.is_action_just_pressed(&"quest_log"):
			close_ending()
		return
	if ending_mode and Input.is_action_just_pressed(&"ending_view"):
		if not try_open_ending(): hud.message("通关后可在灰烬镇回顾结局")
		return
	if quest_mode and Input.is_action_just_pressed(&"quest_log"):
		if player.inventory_open and panel == PanelMode.QUESTS:
			player.inventory_open = false
			panel = PanelMode.BAG
		elif _ready_for_item() and not player.inventory_open:
			open_quest_log()
		return
	if quest_mode and player.inventory_open and panel == PanelMode.QUESTS:
		if Input.is_action_just_pressed(&"bag") or Input.is_action_just_pressed(&"interact"):
			player.inventory_open = false
			panel = PanelMode.BAG
			return
		if Input.is_action_just_pressed(&"bag_prev"):
			move_panel_selection(-1)
		elif Input.is_action_just_pressed(&"bag_next"):
			move_panel_selection(1)
		if Input.is_action_just_pressed(&"bag_use"):
			var operation := "claim" if quests.status(quest_row, quest_metrics()) == "ready" else "accept"
			try_quest_action(quest_row, operation)
		return
	if Input.is_action_just_pressed(&"skill_panel"):
		if not (player.inventory_open and panel == PanelMode.SKILLS) and not mentor_available():
			hud.message("请到灰烬镇技能导师身边强化")
			return
		if player.inventory_open and panel == PanelMode.SKILLS:
			player.inventory_open = false
			panel = PanelMode.BAG
		else:
			player.inventory_open = true
			panel = PanelMode.SKILLS
		return
	if Input.is_action_just_pressed(&"bag"):
		player.inventory_open = not player.inventory_open
		panel = PanelMode.BAG
		return
	if Input.is_action_just_pressed(&"shop"):
		if not (player.inventory_open and panel != PanelMode.BAG) and not merchant_available():
			hud.message("请到灰烬镇商人身边交易")
			return
		if player.inventory_open and panel != PanelMode.BAG:
			panel = PanelMode.BAG
		else:
			player.inventory_open = true
			panel = PanelMode.BUY
		return
	if player.inventory_open:
		if Input.is_action_just_pressed(&"shop_tab") and (panel == PanelMode.BUY or panel == PanelMode.SELL):
			panel = PanelMode.SELL if panel == PanelMode.BUY else PanelMode.BUY
			return
		if Input.is_action_just_pressed(&"bag_prev"):
			move_panel_selection(-1)
		elif Input.is_action_just_pressed(&"bag_next"):
			move_panel_selection(1)
		if Input.is_action_just_pressed(&"bag_use"):
			if panel == PanelMode.SKILLS:
				try_skill_purchase(skill_row)
			elif panel == PanelMode.BUY:
				try_buy(shop_row)
			elif panel == PanelMode.SELL:
				try_sell(selected_slot)
			elif Catalog.kind(inventory.slots[selected_slot]) == "potion":
				try_potion(selected_slot)
			else:
				try_equip(selected_slot)
		elif Input.is_action_just_pressed(&"bag_sell") and (panel == PanelMode.BAG or panel == PanelMode.SELL):
			try_sell(selected_slot)
		elif panel == PanelMode.BAG:
			if Input.is_action_just_pressed(&"bag_drop"):
				try_drop(selected_slot)
			elif Input.is_action_just_pressed(&"unequip_weapon"):
				try_unequip("weapon")
			elif Input.is_action_just_pressed(&"unequip_armor"):
				try_unequip("armor")
	elif Input.is_action_just_pressed(&"interact"):
		try_interact()
	elif Input.is_action_just_pressed(&"potion"):
		try_potion(-1, true)


# Region switch keeps the same player, inventory, RNG and gateway instances.
# Detached forest actors are retained, not respawned; no town combat runs.
func active_navigation():
	return town_navigation if in_town else navigation

func _near(point: Vector2) -> bool:
	return player.global_position.distance_squared_to(point) <= INTERACT_RADIUS * INTERACT_RADIUS and active_navigation().line_clear(player.global_position, point)

func merchant_available() -> bool:
	return not adventure_mode or (in_town and _near(MERCHANT))

func mentor_available() -> bool:
	return not adventure_mode or (in_town and _near(MENTOR))

func interaction_hint() -> String:
	if not adventure_mode:
		return "靠近战利品自动拾取"
	if in_town:
		if quest_mode and _near(ELDER): return "E 与村庄长老对话"
		if _near(TOWN_GATE): return "E 前往幽影森林"
		if _near(MERCHANT): return "E 装备商人"
		if _near(MENTOR): return "E 技能导师"
		if _near(REST): return "E 恢复生命与法力"
		return "靠近NPC或出口按E"
	if in_dungeon:
		if _near(Dungeon.EXIT): return "E 返回幽影森林"
		if _near(Dungeon.BOSS_GATE):
			if boss_mode:
				if boss_defeated: return "暗影领主已击败"
				if boss_started: return "暗影领主战斗中"
				if dungeon.cleared_count()==3: return "E 挑战暗影领主"
			return "E 查看首领封印"
		var room_chest: int = dungeon.nearby_chest(player.global_position, navigation)
		if room_chest >= 0:
			if dungeon.rooms[room_chest]["opened"]: return "宝箱已开启"
			return "E 开启地牢宝箱" if dungeon.rooms[room_chest]["phase"] == "cleared" else "清理房间解锁宝箱"
		return "探索地牢，靠近战利品收取"
	if _near(FOREST_GATE): return "E 返回灰烬镇"
	if dungeon_mode and _near(Dungeon.FOREST_ENTRY):
		return "E 进入遗忘地牢" if dungeon_unlocked() else "清理两个不同营地解锁地牢"
	if exploration_mode:
		var chest: int = exploration.nearby_chest(player.global_position, navigation)
		if chest >= 0:
			if exploration.camps[chest]["opened"]: return "宝箱已开启"
			return "E 开启宝箱" if int(exploration.camps[chest]["clears"]) > 0 else "清理营地解锁宝箱"
	return "靠近战利品自动拾取"

func try_interact() -> bool:
	if not adventure_mode or not _ready_for_item() or player.inventory_open:
		return false
	if in_dungeon:
		if _near(Dungeon.EXIT): return try_dungeon_travel(false)
		if _near(Dungeon.BOSS_GATE): return try_boss_seal()
		var room_chest: int = dungeon.nearby_chest(player.global_position, navigation)
		if room_chest >= 0: return try_dungeon_chest(room_chest)
		hud.message("附近没有可交互对象")
		return false
	if dungeon_mode and not in_town and _near(Dungeon.FOREST_ENTRY):
		return try_dungeon_travel(true)
	if quest_mode and in_town and _near(ELDER):
		return open_quest_log()
	if in_town and _near(MERCHANT):
		player.inventory_open = true
		panel = PanelMode.BUY
		hud.message("欢迎来到灰烬镇商店")
		return true
	if in_town and _near(MENTOR):
		player.inventory_open = true
		panel = PanelMode.SKILLS
		hud.message("选择要解锁或强化的技能")
		return true
	if in_town and _near(REST):
		var id: int = gateway.begin_action("rest", {})
		var before := Vector3(player.stats.hp, player.stats.mp, player.stats.stamina)
		player.stats.heal(player.stats.max_hp)
		player.stats.restore_mp(player.stats.max_mp)
		player.stats.restore_stamina(player.stats.max_stamina)
		var ok := before != Vector3(player.stats.hp, player.stats.mp, player.stats.stamina)
		if ok:
			_play_sound("confirm")
		hud.message("生命、法力与体力已恢复" if ok else "状态已满")
		_item_truth(id, ok)
		return ok
	if (in_town and _near(TOWN_GATE)) or (not in_town and _near(FOREST_GATE)):
		var id: int = gateway.begin_action("travel", {"destination": "forest" if in_town else "town"})
		if in_town:
			_enter_region(false, Vector2(72, 149))
		else:
			_enter_region(true, Vector2(402, 149))
		_item_truth(id, true)
		return true
	if exploration_mode and not in_town:
		var chest: int = exploration.nearby_chest(player.global_position, navigation)
		if chest >= 0:
			return try_open_chest(chest)
	hud.message("附近没有可交互对象")
	return false

func _enter_region(town: bool, arrival: Vector2) -> void:
	if town == in_town or in_dungeon:
		return
	# Projectiles are transient and must never cross a region boundary.
	for bolt in get_tree().get_nodes_in_group(&"projectiles"):
		bolt.spent = true
		bolt.hide()
		bolt.queue_free()
	if town:
		for enemy in actors.get_children():
			if enemy != player and enemy.is_in_group(&"enemies") and not enemy.is_queued_for_deletion():
				actors.remove_child(enemy)
				parked_enemies.append(enemy)
		for wall in $Walls.get_children():
			if exploration_mode or wall is Obstacle:
				$Walls.remove_child(wall)
				parked_obstacles.append(wall)
		if exploration_mode:
			_build_walls()
			town_walls.assign($Walls.get_children())
			exploration.hide()
		forest_loot.hide()
		town_loot.show()
		loot_root = town_loot
	else:
		if exploration_mode:
			for wall in town_walls:
				$Walls.remove_child(wall)
				wall.queue_free()
			town_walls.clear()
			exploration.show()
		for wall in parked_obstacles:
			$Walls.add_child(wall)
		parked_obstacles.clear()
		for enemy in parked_enemies:
			actors.add_child(enemy)
		parked_enemies.clear()
		town_loot.hide()
		forest_loot.show()
		loot_root = forest_loot
	in_town = town
	$Ground.visible = not town
	town_layout.set_town(town)
	if dungeon_mode and is_instance_valid(dungeon):
		dungeon.visible = not town
		dungeon.queue_redraw()
	player.safe_zone = town
	player.inventory_open = false
	panel = PanelMode.BAG
	player.global_position = arrival
	player.velocity = Vector2.ZERO
	player.knockback = Vector2.ZERO
	player.slash_timer = 0.0
	player.skill_flash = 0.0
	if is_instance_valid(highlighted_drop):
		highlighted_drop.highlighted = false
		highlighted_drop.queue_redraw()
	highlighted_drop = null
	if is_instance_valid(sound_bank):
		sound_bank.stop_all()
	feedback.labels.clear()
	feedback.bursts.clear()
	feedback.gear_hits.clear()
	feedback.shake_timer = 0.0
	feedback.camera.offset = Vector2.ZERO
	if exploration_mode:
		update_exploration_camera()
	hud.message("灰烬镇：安全区域" if town else ("幽影森林：探索各处营地" if exploration_mode else "幽影森林：第 %d 波" % wave))

func _exit_tree() -> void:
	for node in parked_enemies + parked_obstacles + dungeon_parked_enemies + dungeon_parked_walls + dungeon_forest_enemies + dungeon_forest_walls:
		if is_instance_valid(node):
			node.free()
	parked_enemies.clear()
	parked_obstacles.clear()

# Legacy try_pickup remains an explicit atomic transaction seam for historical
# tests. Normal gameplay calls this automatic collector instead.
func collect_nearby_loot() -> int:
	if ended or not player.alive:
		return 0
	var candidates: Array[Node] = []
	for drop in loot_root.get_children():
		if drop.claimed or drop.is_queued_for_deletion():
			continue
		var distance: float = player.global_position.distance_squared_to(drop.global_position)
		if distance > PICKUP_RADIUS * PICKUP_RADIUS:
			drop.auto_blocked = false
			continue
		if not drop.auto_blocked and active_navigation().line_clear(player.global_position, drop.global_position):
			candidates.append(drop)
	if player.inventory_open:
		return 0
	candidates.sort_custom(func(a, b):
		var da: float = player.global_position.distance_squared_to(a.global_position)
		var db: float = player.global_position.distance_squared_to(b.global_position)
		return a.drop_id < b.drop_id if da == db else da < db)
	var collected := 0
	for drop in candidates:
		var item: String = drop.item_id
		var gold: int = drop.gold
		var item_fits: bool = item.is_empty() or inventory.can_accept(item)
		if gold < 0 or (not item_fits and gold <= 0) or (item.is_empty() and gold == 0):
			continue
		if not item.is_empty() and not Catalog.valid(item):
			continue
		var id: int = gateway.begin_action("auto_pickup", {})
		var drop_id: int = drop.drop_id
		var ok := false
		if item_fits:
			ok = drop.claim(inventory)
		else:
			# A full bag no longer prevents collecting the coin portion.
			ok = inventory.accept_loot("", gold)
			if ok:
				drop.gold = 0
				drop.queue_redraw()
		if ok:
			_play_sound("pickup")
			collected += 1
			if gold > 0:
				feedback.pop(player.global_position, "金币 +%d" % gold, Color("e7bb58"))
			hud.message(Zh.item_name(item) if item_fits and not item.is_empty() else ("金币已拾取，背包已满" if not item_fits else "已拾取金币"))
		if gateway.enabled:
			var snapshot: Dictionary = state_snapshot()
			snapshot["pickup_drop_id"] = drop_id
			snapshot["pickup_gold_delta"] = gold if ok else 0
			snapshot["pickup_item_id"] = item if ok and item_fits else ""
			snapshot["pickup_bundle_complete"] = ok and item_fits
			gateway.record_truth(id, ok, snapshot)
	return collected


# Normal adventure uses independent camps. Legacy scenes retain wave rules.
func tick_exploration(delta: float) -> void:
	if not exploration_mode or in_town or in_dungeon or ended or not player.alive:
		return
	exploration.discover(player.global_position)
	for i in range(exploration.camps.size()):
		var camp: Dictionary = exploration.camps[i]
		var distance: float = player.global_position.distance_to(Exploration.CENTERS[i])
		if camp["phase"] == "cleared":
			camp["timer"] = maxf(0.0, float(camp["timer"]) - maxf(0.0, delta))
			if float(camp["timer"]) <= 0.0 and distance > Exploration.REARM:
				camp["phase"] = "dormant"
		if camp["phase"] == "dormant" and distance <= Exploration.ACTIVATE:
			camp["discovered"] = true
			_spawn_camp(i)
	exploration.queue_redraw()
	if dungeon_mode:
		dungeon.forest_unlocked = dungeon_unlocked()
		dungeon.queue_redraw()

func _spawn_camp(i: int) -> void:
	var camp: Dictionary = exploration.camps[i]
	if camp["phase"] != "dormant":
		return
	var occupied: Array[Vector2] = []
	for actor in actors.get_children():
		if actor.is_in_group(&"enemies") and not actor.is_queued_for_deletion():
			occupied.append(actor.global_position)
	var positions: Array[Vector2] = []
	for offset in Exploration.SPAWN_OFFSETS:
		var point: Vector2 = Exploration.CENTERS[i] + offset
		if _spawn_clear(point, occupied):
			positions.append(point)
			occupied.append(point)
		if positions.size() == 4:
			break
	# Do not commit a partial encounter. Retry on the next tick.
	if positions.size() != 4:
		return
	var rank: int = i + 1 + int(camp["clears"])
	camp["remaining"] = 4
	camp["phase"] = "active"
	remaining += 4
	for j in range(4):
		var scene: PackedScene = SlimeScene
		if rank >= 2 and j == 1:
			scene = SkeletonScene
		elif rank >= 2 and j == 3:
			scene = ArcherScene
		elif rank >= 3 and j == 2:
			scene = EliteScene
		var enemy = scene.instantiate()
		next_enemy_id += 1
		enemy.enemy_id = next_enemy_id
		enemy.polished = presentation_mode
		enemy.target = player
		enemy.navigation = navigation
		enemy.position = positions[j]
		enemy.set_meta("camp_id", i)
		enemy.set_meta("encounter_wave", rank)
		enemy.died.connect(_on_enemy_died)
		enemy.damaged.connect(_on_enemy_damaged)
		actors.add_child(enemy)
		enemy.scale_for_wave(rank)
	hud.message("发现%s" % Exploration.NAMES[i])

func _on_camp_enemy_died(enemy) -> void:
	var i := int(enemy.get_meta("camp_id", -1))
	if i < 0 or i >= exploration.camps.size():
		return
	var camp: Dictionary = exploration.camps[i]
	camp["remaining"] = maxi(0, int(camp["remaining"]) - 1)
	if camp["remaining"] == 0 and camp["phase"] == "active":
		camp["clears"] = int(camp["clears"]) + 1
		camp["phase"] = "cleared"
		camp["timer"] = Exploration.RESPAWN
		exploration.completed += 1
		wave = exploration.completed + 1
		hud.wave = wave
		hud.message("%s已清理，宝箱可开启" % Exploration.NAMES[i] if not camp["opened"] else "%s已清理" % Exploration.NAMES[i])
		exploration.queue_redraw()

func try_open_chest(i: int) -> bool:
	var id: int = gateway.begin_action("open_chest", {"chest_id": i})
	var ok := false
	var created := -1
	if exploration_mode and not in_town and not in_dungeon and _ready_for_item() and not player.inventory_open and i >= 0 and i < exploration.camps.size():
		var camp: Dictionary = exploration.camps[i]
		if exploration.nearby_chest(player.global_position, navigation) == i and int(camp["clears"]) > 0 and not camp["opened"]:
			var drop = spawn_loot(exploration.chest_at(i), Exploration.REWARDS[i], Exploration.GOLD[i])
			created = drop.drop_id
			camp["opened"] = true
			ok = true
			exploration.queue_redraw()
	if ok:
		_play_sound("confirm")
	hud.message("宝箱已开启，靠近收取奖励" if ok else "宝箱已开启或尚未清理营地")
	if gateway.enabled:
		var snapshot := state_snapshot()
		snapshot["created_drop_id"] = created
		gateway.record_truth(id, ok, snapshot)
	return ok

# Dungeon is a third isolated region. Only the active region owns live actors,
# collision bodies, and the pickup root. Existing scene modes remain unchanged.
func dungeon_unlocked() -> bool:
	if not dungeon_mode or not exploration_mode:
		return false
	var distinct := 0
	for camp in exploration.camps:
		if int(camp["clears"]) > 0:
			distinct += 1
	return distinct >= 2

func try_dungeon_travel(enter: bool) -> bool:
	var id: int = gateway.begin_action("travel", {"destination":"dungeon" if enter else "forest"})
	var ok := false
	if dungeon_mode and not in_town and _ready_for_item() and not player.inventory_open:
		if enter and not in_dungeon and _near(Dungeon.FOREST_ENTRY) and dungeon_unlocked():
			_switch_dungeon(true)
			ok = true
		elif not enter and in_dungeon and _near(Dungeon.EXIT):
			_switch_dungeon(false)
			ok = true
	if not ok:
		hud.message("地牢尚未解锁或不在入口附近")
	_item_truth(id, ok)
	return ok

func _detach_dungeon_region(enemies: Array[Node], walls: Array[Node]) -> void:
	for enemy in actors.get_children():
		if enemy != player and enemy.is_in_group(&"enemies") and not enemy.is_queued_for_deletion():
			actors.remove_child(enemy)
			enemies.append(enemy)
	for wall in $Walls.get_children():
		$Walls.remove_child(wall)
		walls.append(wall)

func _restore_dungeon_region(enemies: Array[Node], walls: Array[Node]) -> void:
	for wall in walls:
		$Walls.add_child(wall)
	walls.clear()
	for enemy in enemies:
		actors.add_child(enemy)
	enemies.clear()

func _switch_dungeon(enter: bool) -> void:
	for bolt in get_tree().get_nodes_in_group(&"projectiles"):
		bolt.spent = true
		bolt.hide()
		bolt.queue_free()
	if enter:
		forest_remaining_saved = remaining
		forest_navigation_saved = navigation
		_detach_dungeon_region(dungeon_forest_enemies, dungeon_forest_walls)
		navigation = dungeon_navigation
		if not dungeon_built:
			_build_large_walls()
			for rect in Dungeon.STATIC_RECTS:
				var body = Obstacle.new()
				body.polished = presentation_mode
				body.configure(rect, 2)
				$Walls.add_child(body)
			for rect in Dungeon.GATES:
				var body = Obstacle.new()
				body.polished = presentation_mode
				body.configure(rect, 3)
				$Walls.add_child(body)
				dungeon_gates.append(body)
			dungeon_navigation.configure(dungeon.collision_rects(), Dungeon.WALKABLE, Dungeon.GRID)
			dungeon_built = true
		else:
			_restore_dungeon_region(dungeon_parked_enemies, dungeon_parked_walls)
		remaining = dungeon_remaining_saved
		forest_loot.hide()
		dungeon_loot.show()
		loot_root = dungeon_loot
	else:
		dungeon_remaining_saved = remaining
		_detach_dungeon_region(dungeon_parked_enemies, dungeon_parked_walls)
		navigation = forest_navigation_saved
		_restore_dungeon_region(dungeon_forest_enemies, dungeon_forest_walls)
		remaining = forest_remaining_saved
		dungeon_loot.hide()
		forest_loot.show()
		loot_root = forest_loot
	in_dungeon = enter
	dungeon.active = enter
	dungeon.forest_unlocked = dungeon_unlocked()
	dungeon.queue_redraw()
	$Ground.visible = not enter
	exploration.visible = not enter
	town_layout.visible = not enter
	player.global_position = Vector2(72,270) if enter else Vector2(882,270)
	player.velocity = Vector2.ZERO
	player.knockback = Vector2.ZERO
	player.slash_timer = 0.0
	player.skill_flash = 0.0
	if is_instance_valid(highlighted_drop):
		highlighted_drop.highlighted = false
		highlighted_drop.queue_redraw()
	highlighted_drop = null
	if is_instance_valid(sound_bank):
		sound_bank.stop_all()
	feedback.labels.clear()
	feedback.bursts.clear()
	feedback.gear_hits.clear()
	feedback.shake_timer = 0.0
	feedback.camera.offset = Vector2.ZERO
	update_exploration_camera()
	hud.message("遗忘地牢：清理房间解除封印" if enter else "返回幽影森林")

func tick_dungeon(_delta: float) -> void:
	if not in_dungeon or ended or not player.alive:
		return
	var i: int = dungeon.room_at(player.global_position)
	if dungeon.room_unlocked(i):
		dungeon.discovered[i] = true
		if dungeon.rooms[i]["phase"] == "dormant" and player.global_position.distance_to(Dungeon.CENTERS[i]) <= 150.0:
			_spawn_dungeon_room(i)
	dungeon.queue_redraw()

func _spawn_dungeon_room(i: int) -> void:
	if not in_dungeon or not dungeon.room_unlocked(i) or dungeon.rooms[i]["phase"] != "dormant":
		return
	var occupied: Array[Vector2] = []
	for actor in actors.get_children():
		if actor.is_in_group(&"enemies") and not actor.is_queued_for_deletion():
			occupied.append(actor.global_position)
	var positions: Array[Vector2] = []
	for offset in Dungeon.OFFSETS:
		var point: Vector2 = Dungeon.CENTERS[i] + offset
		if _spawn_clear(point, occupied):
			positions.append(point)
			occupied.append(point)
		if positions.size() == 4: break
	if positions.size() != 4: return
	var rank: int = Dungeon.RANKS[i]
	var scenes: Array[PackedScene] = [SlimeScene, SkeletonScene, EliteScene, ArcherScene]
	if i == 2:
		scenes[0] = EliteScene
	dungeon.rooms[i]["phase"] = "active"
	dungeon.rooms[i]["remaining"] = 4
	remaining += 4
	for j in range(4):
		var enemy = scenes[j].instantiate()
		next_enemy_id += 1
		enemy.enemy_id = next_enemy_id
		enemy.polished = presentation_mode
		enemy.target = player
		enemy.navigation = navigation
		enemy.position = positions[j]
		enemy.set_meta("dungeon_room", i)
		enemy.set_meta("encounter_wave", rank)
		enemy.died.connect(_on_enemy_died)
		enemy.damaged.connect(_on_enemy_damaged)
		actors.add_child(enemy)
		enemy.scale_for_wave(rank)
	hud.message("挑战：%s" % Dungeon.NAMES[i])

func _on_dungeon_enemy_died(enemy) -> void:
	var i := int(enemy.get_meta("dungeon_room", -1))
	if i < 0 or i >= dungeon.rooms.size(): return
	var room: Dictionary = dungeon.rooms[i]
	room["remaining"] = maxi(0,int(room["remaining"])-1)
	if room["remaining"] != 0 or room["phase"] != "active": return
	room["phase"] = "cleared"
	if i < dungeon_gates.size() and is_instance_valid(dungeon_gates[i]):
		var body: Node = dungeon_gates[i]
		$Walls.remove_child(body)
		body.queue_free()
		dungeon_gates[i] = null
		dungeon_navigation.configure(dungeon.collision_rects(), Dungeon.WALKABLE, Dungeon.GRID)
	dungeon.queue_redraw()
	hud.message("%s已清理，宝箱解锁" % Dungeon.NAMES[i])

func try_dungeon_chest(i: int) -> bool:
	var id: int = gateway.begin_action("open_dungeon_chest", {"room_id":i})
	var ok := false
	var created := -1
	if in_dungeon and _ready_for_item() and not player.inventory_open and i >= 0 and i < dungeon.rooms.size():
		var room: Dictionary = dungeon.rooms[i]
		if dungeon.nearby_chest(player.global_position, navigation) == i and room["phase"] == "cleared" and not room["opened"]:
			var drop = spawn_loot(dungeon.chest_at(i), Dungeon.ITEMS[i], Dungeon.GOLD[i])
			created = drop.drop_id
			room["opened"] = true
			ok = true
			dungeon.queue_redraw()
	if ok:
		_play_sound("confirm")
	hud.message("地牢宝箱已开启" if ok else "宝箱未解锁或已经开启")
	if gateway.enabled:
		var snapshot := state_snapshot()
		snapshot["created_drop_id"] = created
		gateway.record_truth(id,ok,snapshot)
	return ok

func try_boss_seal() -> bool:
	if boss_mode:
		return try_start_boss()
	# Read-only preview: no boss scene, loot, or progression mutation yet.
	if not in_dungeon or not _ready_for_item() or player.inventory_open or not _near(Dungeon.BOSS_GATE): return false
	hud.message("首领封印已解除，首领战将在后续开放" if dungeon.cleared_count()==3 else "清理全部三个房间解除封印")
	return false


# Quest progress is derived from real world state, not visual notifications.
func quest_metrics() -> Dictionary:
	var distinct := 0
	if is_instance_valid(exploration):
		for camp in exploration.camps:
			if int(camp["clears"]) > 0: distinct += 1
	var metrics := {"camps":distinct, "rooms":dungeon.cleared_count() if is_instance_valid(dungeon) else 0,
		"kills":kills, "visited":exploration.visited.size() if is_instance_valid(exploration) else 0,
		"gear":QuestBook.high_quality_gear(inventory.weapon, inventory.armor)}
	if ending_mode: metrics["boss"] = 1 if boss_defeated else 0
	return metrics

func elder_available() -> bool:
	return quest_mode and in_town and _near(ELDER)

func open_quest_log() -> bool:
	if not quest_mode or not _ready_for_item() or player.inventory_open: return false
	player.inventory_open = true
	panel = PanelMode.QUESTS
	var main: int = quests.main_row()
	quest_row = main if main >= 0 else (QuestBook.FINAL_ROW if ending_mode else 3)
	return true

func try_quest_action(row: int, operation: String) -> bool:
	if not quest_mode or operation not in ["accept", "claim"]: return false
	var quest_id: String = quests.definitions[row]["id"] if quests.row_valid(row) else ""
	var action_id: int = gateway.begin_action("quest_" + operation, {"quest_id":quest_id})
	var metrics := quest_metrics()
	var gold_before: int = inventory.gold
	var ok := false
	if _ready_for_item() and player.inventory_open and panel == PanelMode.QUESTS and elder_available():
		if operation == "accept": ok = quests.accept(row, metrics)
		else: ok = quests.claim(row, metrics, inventory, player.stats)
	if ok:
		_play_sound("confirm")
		hud.message("任务已接受" if operation == "accept" else "任务奖励已领取")
		if ending_mode and row == QuestBook.FINAL_ROW and operation == "claim":
			_commit_ending()
	else:
		hud.message("请与长老对话并检查任务状态")
	if gateway.enabled:
		var snapshot := state_snapshot()
		snapshot["quest_gold_delta"] = inventory.gold - gold_before
		snapshot["quest_reward_xp"] = int(quests.definitions[row]["xp"]) if ok and operation == "claim" else 0
		gateway.record_truth(action_id, ok, snapshot)
	return ok


func _play_sound(cue: String) -> void:
	if is_instance_valid(sound_bank):
		sound_bank.play_cue(cue)

func _handle_sound_input() -> void:
	if not is_instance_valid(sound_bank):
		return
	if Input.is_action_just_pressed(&"sound_mute"):
		sound_bank.set_muted(not sound_bank.muted)
		hud.message("音效已静音" if sound_bank.muted else "音效已开启")
	elif Input.is_action_just_pressed(&"sound_down"):
		sound_bank.set_volume_percent(sound_bank.volume_percent - 10)
		hud.message("音效音量 %d%%" % sound_bank.volume_percent)
	elif Input.is_action_just_pressed(&"sound_up"):
		sound_bank.set_volume_percent(sound_bank.volume_percent + 10)
		hud.message("音效音量 %d%%" % sound_bank.volume_percent)

# Phase 3 is opt-in; historical scenes retain the read-only seal preview.
func boss_snapshot() -> Dictionary:
	var result := {"started":boss_started,"defeated":boss_defeated,"summoned":boss_summoned,"reward_drop_id":boss_reward_drop_id}
	if boss_defeated:
		result.merge({"hp":0,"max_hp":600,"stage":3},true)
	elif is_instance_valid(boss_actor):
		result.merge(boss_actor.encounter_snapshot(),true)
	return result

func try_start_boss() -> bool:
	var id: int = gateway.begin_action("boss_start", {})
	var ok := false
	if boss_mode and in_dungeon and _ready_for_item() and not player.inventory_open and _near(Dungeon.BOSS_GATE) and dungeon.cleared_count()==3 and not boss_started and not boss_defeated:
		var occupied: Array[Vector2] = []
		if _spawn_clear(BOSS_SPAWN, occupied):
			boss_started = true
			dungeon.boss_status = "暗影领主已苏醒"
			dungeon.queue_redraw()
			boss_actor = BossScene.instantiate()
			next_enemy_id += 1
			boss_actor.enemy_id = next_enemy_id
			boss_actor.polished = presentation_mode
			boss_actor.target = player
			boss_actor.navigation = navigation
			boss_actor.position = BOSS_SPAWN
			boss_actor.died.connect(_on_enemy_died)
			boss_actor.damaged.connect(_on_enemy_damaged)
			boss_actor.stage_changed.connect(_on_boss_stage)
			remaining += 1
			actors.add_child(boss_actor)
			ok = true
			_play_sound("confirm")
	hud.message("暗影领主苏醒！" if ok else ("暗影领主已击败" if boss_defeated else ("首领已苏醒" if boss_started else "清理三个房间并靠近首领封印")))
	_item_truth(id,ok)
	return ok

func _on_boss_stage(stage: int) -> void:
	if ended or not in_dungeon or boss_defeated: return
	hud.message("暗影领主：第 %d 阶段" % stage)
	feedback.shake(3.0)
	_play_sound("thunder")
	if stage != 3 or boss_summoned: return
	boss_summoned = true
	var occupied: Array[Vector2] = [boss_actor.global_position]
	for actor in actors.get_children():
		if actor.is_in_group(&"enemies") and not actor.is_queued_for_deletion():
			occupied.append(actor.global_position)
	var count := 0
	for point: Vector2 in [Vector2(720,200),Vector2(880,340),Vector2(700,340),Vector2(880,200),Vector2(800,100),Vector2(800,465),Vector2(700,270),Vector2(900,270)]:
		if not _spawn_clear(point,occupied): continue
		occupied.append(point)
		var guard = SkeletonScene.instantiate()
		next_enemy_id += 1
		guard.enemy_id = next_enemy_id
		guard.polished = presentation_mode
		guard.target = player
		guard.navigation = navigation
		guard.position = point
		guard.set_meta("boss_guard",true)
		guard.died.connect(_on_enemy_died)
		guard.damaged.connect(_on_enemy_damaged)
		actors.add_child(guard)
		guard.scale_for_wave(5)
		guard.alerted = true
		remaining += 1
		count += 1
		if count == 2: break

func _finish_boss(enemy, xp: int) -> void:
	if boss_defeated or ended or not in_dungeon: return
	boss_defeated = true
	dungeon.boss_status = "暗影领主已击败"
	dungeon.queue_redraw()
	remaining = maxi(0,remaining-1)
	kills += 1
	hud.kills = kills
	for actor in actors.get_children():
		if actor.has_meta("boss_guard") and not actor.is_queued_for_deletion():
			actor.hide()
			actor.set_physics_process(false)
			actor.set_deferred("collision_layer",0)
			actor.queue_free()
			remaining = maxi(0,remaining-1)
	for bolt in get_tree().get_nodes_in_group(&"projectiles"):
		if not bolt.friendly:
			bolt.spent = true
			bolt.hide()
			bolt.queue_free()
	player.stats.grant_exp(xp)
	var reward = spawn_loot(enemy.global_position,"dawnplate",180)
	boss_reward_drop_id = reward.drop_id
	feedback.burst(enemy.global_position)
	_play_sound("level")
	hud.message("暗影领主已击败！传说战利品已掉落")


func advance_adventure_clock(delta: float) -> void:
	# Fixed simulation time, not wall time; stops permanently on first completion.
	if ending_mode and not ended and _completion.is_empty():
		adventure_elapsed += maxf(0.0, delta)

func story_completed() -> bool:
	return not _completion.is_empty()

func completion_snapshot() -> Dictionary:
	return _completion.duplicate(true)

func _commit_ending() -> void:
	if not ending_mode or story_completed() or not boss_defeated or not quests.claimed.has("main_dawn"):
		return
	var metrics := quest_metrics()
	_completion = {"elapsed_seconds":floori(adventure_elapsed), "level":player.stats.level,
		"kills":kills, "gold":inventory.gold, "camps":metrics["camps"], "rooms":metrics["rooms"],
		"visited":metrics["visited"], "exploration_percent":exploration.percent(),
		"quests_claimed":quests.claimed.size(), "quests_total":quests.definitions.size(), "boss_defeated":true}
	player.inventory_open = true
	panel = PanelMode.ENDING
	hud.message("主线通关！灰烬镇迎来了黎明")

func try_open_ending() -> bool:
	# Replay is safe-town only and never grants rewards or emits gameplay events.
	if not ending_mode or not story_completed() or not in_town or not _ready_for_item() or player.inventory_open:
		return false
	player.inventory_open = true
	panel = PanelMode.ENDING
	return true

func close_ending() -> bool:
	if not ending_mode or not player.inventory_open or panel != PanelMode.ENDING:
		return false
	player.inventory_open = false
	panel = PanelMode.BAG
	return true
