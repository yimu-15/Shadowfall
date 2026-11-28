extends Control
const Store = preload("res://scripts/save/save_store.gd")
const Checkpoint = preload("res://scripts/save/checkpoint.gd")
const Style = preload("res://scripts/ui/menu_style.gd")
const Difficulty = preload("res://scripts/core/difficulty.gd")
const DisplayOptions = preload("res://scripts/presentation/display_settings.gd")
const GAME := "res://scenes/save_adventure.tscn"
var listing: Dictionary = {}
var status: Label
var settings_box: VBoxContainer
var main_box: VBoxContainer
var new_confirm := false
var preferences: Dictionary = {}
var difficulty := "normal"

func _ready() -> void:
	theme = Style.theme()
	texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	preferences = Store.settings()
	DisplayOptions.apply(preferences)
	listing = Store.read(Store.PATH,"checkpoint",Checkpoint.valid)
	var bg := ColorRect.new()
	bg.color = Color("151e28")
	add_child(bg)
	bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var center := CenterContainer.new()
	add_child(center)
	center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation",4)
	center.add_child(box)
	box.add_child(Style.label("暗影陨落",27,Color("e4c98a")))
	box.add_child(Style.label("SHADOWFALL  ·  v0.3.0",10))
	main_box = VBoxContainer.new()
	box.add_child(main_box)
	var resume := Style.button(main_box,"继续游戏",_continue)
	resume.disabled = listing.is_empty()
	var choice := OptionButton.new()
	for name in Difficulty.LABELS: choice.add_item(name)
	choice.select(1)
	main_box.add_child(Style.label("新游戏难度（读档保持原难度）",10))
	main_box.add_child(choice)
	choice.item_selected.connect(func(index: int):
		difficulty = Difficulty.IDS[index]
		new_confirm = false
		status.text = "新游戏难度："+Difficulty.label(difficulty))
	Style.button(main_box,"开始新游戏",_new_game)
	Style.button(main_box,"设置",_toggle_settings)
	Style.button(main_box,"退出游戏",func(): get_tree().quit())
	status = Style.label("",10)
	box.add_child(status)
	_refresh_status()
	settings_box = VBoxContainer.new()
	box.add_child(settings_box)
	var slider := HSlider.new()
	slider.min_value = 0
	slider.max_value = 100
	slider.step = 1
	slider.value = preferences["volume"]
	var volume_label := Style.label("音效音量 %d%%" % int(slider.value),10)
	settings_box.add_child(volume_label)
	settings_box.add_child(slider)
	slider.value_changed.connect(func(value: float):
		preferences["volume"] = int(value)
		volume_label.text = "音效音量 %d%%" % int(value)
		_save_settings())
	var mute := CheckButton.new()
	mute.text = "静音"
	mute.button_pressed = preferences["muted"]
	settings_box.add_child(mute)
	mute.toggled.connect(func(value: bool):
		preferences["muted"] = value
		_save_settings())
	var res := OptionButton.new()
	for value in DisplayOptions.IDS: res.add_item(value)
	res.select(DisplayOptions.IDS.find(preferences["resolution"]))
	settings_box.add_child(res)
	res.item_selected.connect(func(index: int):
		preferences["resolution"] = DisplayOptions.IDS[index]
		DisplayOptions.apply(preferences)
		_save_settings())
	var fullscreen := CheckButton.new()
	fullscreen.text = "全屏"
	fullscreen.button_pressed = preferences["fullscreen"]
	settings_box.add_child(fullscreen)
	fullscreen.toggled.connect(func(value: bool):
		preferences["fullscreen"] = value
		DisplayOptions.apply(preferences)
		_save_settings())
	Style.button(settings_box,"返回",_toggle_settings)
	settings_box.hide()
	if not resume.disabled: resume.grab_focus()

func _refresh_status() -> void:
	if listing.is_empty(): status.text = "暂无可用存档"
	else:
		status.text = "%s · 等级 %d · %s" % ["备份存档" if listing["backup"] else "存档可用",int(listing["data"]["player"]["player_level"]),Difficulty.label(str(listing["data"].get("difficulty","normal")))]

func _toggle_settings() -> void:
	settings_box.visible = not settings_box.visible
	main_box.visible = not settings_box.visible
	new_confirm = false
	_refresh_status()

func _save_settings() -> void:
	status.text = "设置已保存" if Store.write(Store.SETTINGS,"settings",preferences,Store.valid_settings) else "设置保存失败"

func _continue() -> void:
	listing = Store.read(Store.PATH,"checkpoint",Checkpoint.valid)
	if listing.is_empty():
		status.text = "存档不可用，请开始新游戏"
		return
	Store.pending = listing["data"]
	get_tree().change_scene_to_file(GAME)

func _new_game() -> void:
	if not listing.is_empty() and not new_confirm:
		new_confirm = true
		status.text = "再次点击新游戏；下次存档将覆盖旧进度"
		return
	Store.pending.clear()
	Store.new_difficulty = difficulty
	get_tree().change_scene_to_file(GAME)
