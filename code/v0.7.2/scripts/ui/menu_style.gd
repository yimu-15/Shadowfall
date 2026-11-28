extends RefCounted
const Zh = preload("res://scripts/ui/zh_cn.gd")
static func theme() -> Theme:
	var t := Theme.new()
	t.default_font = Zh.FONT
	t.default_font_size = 12
	for key in ["normal","hover","pressed","disabled","focus"]:
		var style := StyleBoxFlat.new()
		style.bg_color = Color("26333e") if key=="normal" else (Color("364b59") if key=="hover" else Color("202833"))
		style.set_border_width_all(1)
		style.border_color = Color("a08b63") if key=="focus" else Color("50606a")
		style.set_corner_radius_all(3)
		t.set_stylebox(key,"Button",style)
	return t

static func label(text: String, size: int = 12, tint: Color = Color("e0dfce")) -> Label:
	var node := Label.new()
	node.text = text
	node.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	node.add_theme_font_size_override("font_size",size)
	node.add_theme_color_override("font_color",tint)
	return node

static func button(parent: Node, text: String, callback: Callable) -> Button:
	var node := Button.new()
	node.text = text
	node.custom_minimum_size = Vector2(180,23)
	node.pressed.connect(callback)
	parent.add_child(node)
	return node
