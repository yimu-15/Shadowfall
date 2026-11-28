extends "res://scripts/world/forest.gd"
const Store = preload("res://scripts/save/save_store.gd")
const Checkpoint = preload("res://scripts/save/checkpoint.gd")
const MenuStyle = preload("res://scripts/ui/menu_style.gd")
const Difficulty = preload("res://scripts/core/difficulty.gd")
const Meter = preload("res://scripts/presentation/perf_meter.gd")
const MENU := "res://scenes/main_menu.tscn"
var save_path := Store.PATH
var settings_path := Store.SETTINGS
var pause_layer: CanvasLayer
var pause_status: Label
var paused_menu := false
var exit_confirm := false
var save_button: Button
var save_exit_button: Button
var reload_button: Button
var continue_button: Button
var pause_title: Label
var meter
var reload_confirm := false

func _ready() -> void:
	super._ready()
	player.difficulty_id = Store.new_difficulty if Difficulty.valid(Store.new_difficulty) else "normal"
	Store.new_difficulty = "normal"
	InputSetup._bind_key(&"perf_sample",KEY_F9)
	meter = Meter.new()
	add_child(meter)
	InputSetup._bind_key(&"checkpoint_save",KEY_F5)
	InputSetup._bind_key(&"pause_menu",KEY_ESCAPE)
	var preferences := Store.settings(settings_path)
	sound_bank.set_volume_percent(int(preferences["volume"]))
	sound_bank.set_muted(preferences["muted"])
	var continuing := not Store.pending.is_empty()
	if continuing:
		var data := Store.pending.duplicate(true)
		Store.pending.clear()
		if not Checkpoint.restore(self,data): hud.message("存档恢复失败，已启动新游戏")
	_build_pause()
	if not smoke_mode and not continuing: hud.message("F5 镇内存档 · Esc 菜单 · E 交互")

func can_save() -> bool:
	return in_town and not ended and player.alive and player.action==PlayerScript.Action.READY and not gateway.enabled

func save_checkpoint() -> bool:
	if not can_save():
		hud.message("仅存活且在灰烬镇时可存档")
		return false
	var ok := Store.write(save_path,"checkpoint",Checkpoint.capture(self),Checkpoint.valid)
	hud.message("冒险进度已保存" if ok else "存档失败，旧存档保留")
	return ok

func _physics_process(delta: float) -> void:
	if gateway.enabled and meter.active: meter.cancel()
	if not smoke_mode:
		if Input.is_action_just_pressed(&"perf_sample") and not gateway.enabled and not ended:
			if meter.active: meter.cancel()
			else:
				meter.start("town" if in_town else ("dungeon" if in_dungeon else "forest"))
				hud.message("性能采样开始：600帧，F9取消")
		if Input.is_action_just_pressed(&"pause_menu") or Input.is_action_just_pressed(&"restart_run"):
			_open_pause()
			return
		if Input.is_action_just_pressed(&"checkpoint_save"):
			save_checkpoint()
	super._physics_process(delta)

func try_interact() -> bool:
	var was_town := in_town
	var at_rest: bool = in_town and _near(REST) and _ready_for_item() and not player.inventory_open
	var ok := super.try_interact()
	if not smoke_mode and not gateway.enabled and ((ok and not was_town and in_town) or at_rest):
		save_checkpoint()
	return ok

func try_quest_action(row: int, operation: String) -> bool:
	var ok := super.try_quest_action(row,operation)
	if ok and operation=="claim" and not smoke_mode and not gateway.enabled: save_checkpoint()
	return ok

func _handle_sound_input() -> void:
	var before := Vector2i(sound_bank.volume_percent,int(sound_bank.muted))
	super._handle_sound_input()
	if before != Vector2i(sound_bank.volume_percent,int(sound_bank.muted)):
		var preferences := Store.settings(settings_path)
		preferences["volume"] = sound_bank.volume_percent
		preferences["muted"] = sound_bank.muted
		if not gateway.enabled: Store.write(settings_path,"settings",preferences,Store.valid_settings)

func _build_pause() -> void:
	pause_layer = CanvasLayer.new()
	pause_layer.layer = 20
	pause_layer.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(pause_layer)
	var backdrop := ColorRect.new()
	backdrop.color = Color(0.04,0.06,0.09,0.96)
	pause_layer.add_child(backdrop)
	backdrop.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var center := CenterContainer.new()
	pause_layer.add_child(center)
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	center.theme = MenuStyle.theme()
	center.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	var box := VBoxContainer.new()
	center.add_child(box)
	pause_title = MenuStyle.label("冒险暂停",20,Color("e4c98a"))
	box.add_child(pause_title)
	continue_button = MenuStyle.button(box,"继续冒险",_close_pause)
	reload_button = MenuStyle.button(box,"读取上次存档",_reload_checkpoint)
	save_button = MenuStyle.button(box,"保存进度",_pause_save)
	save_exit_button = MenuStyle.button(box,"保存并返回主菜单",_save_exit)
	MenuStyle.button(box,"不保存并返回主菜单",_exit_without_save)
	pause_status = MenuStyle.label("",10)
	box.add_child(pause_status)
	pause_layer.hide()

func _open_pause() -> void:
	if paused_menu: return
	paused_menu = true
	exit_confirm = false
	reload_confirm = false
	meter.cancel()
	pause_title.text = "你已阵亡" if ended else "冒险暂停"
	continue_button.disabled = ended
	reload_button.disabled = gateway.enabled or Store.read(save_path,"checkpoint",Checkpoint.valid).is_empty()
	pause_status.text = "读取检查点会丢失未保存进度" if ended else ("灰烬镇安全存档" if can_save() else "当前不可存档；返回灰烬镇或读取旧进度")
	save_button.disabled = not can_save()
	save_exit_button.disabled = not can_save()
	pause_layer.show()
	get_tree().paused = true

func _close_pause() -> void:
	if ended: return
	pause_layer.hide()
	paused_menu = false
	exit_confirm = false
	get_tree().paused = false

func _pause_save() -> void:
	reload_confirm = false
	var ok := save_checkpoint()
	pause_status.text = "冒险进度已保存" if ok else "保存失败"
	if ok: reload_button.disabled = false
	exit_confirm = false

func _save_exit() -> void:
	if save_checkpoint(): _return_menu()
	else: pause_status.text = "保存失败，未退出"

func _exit_without_save() -> void:
	reload_confirm = false
	if not exit_confirm:
		exit_confirm = true
		pause_status.text = "再次点击确认；未保存的进度将丢失"
		return
	_return_menu()

func _return_menu() -> void:
	get_tree().paused = false
	Store.pending.clear()
	get_tree().change_scene_to_file(MENU)


func _on_player_died() -> void:
	super._on_player_died()
	if not smoke_mode and not gateway.enabled: _open_pause.call_deferred()

func checkpoint_for_reload() -> Dictionary:
	if gateway.enabled: return {}
	return Store.read(save_path,"checkpoint",Checkpoint.valid).get("data",{})

func _reload_checkpoint() -> void:
	exit_confirm = false
	var data := checkpoint_for_reload()
	if data.is_empty():
		pause_status.text = "暂无有效存档"
		return
	if not reload_confirm:
		reload_confirm = true
		pause_status.text = "再次点击读取；未保存的进度将丢失"
		return
	Store.pending = data
	get_tree().paused = false
	get_tree().reload_current_scene()

func state_snapshot() -> Dictionary:
	var snapshot := super.state_snapshot()
	snapshot["difficulty"] = player.difficulty_id
	return snapshot
