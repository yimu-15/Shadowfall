extends RefCounted
const IDS := ["960x540","1280x720","1600x900"]
const SIZES := [Vector2i(960,540),Vector2i(1280,720),Vector2i(1600,900)]

static func requested_size(id: String) -> Vector2i:
	var i := IDS.find(id)
	return SIZES[i if i>=0 else 0]

static func apply(preferences: Dictionary) -> void:
	if DisplayServer.get_name()=="headless": return
	if preferences.get("fullscreen",false):
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN)
	else:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)
		var area := DisplayServer.screen_get_usable_rect(DisplayServer.window_get_current_screen())
		var wanted := requested_size(str(preferences.get("resolution","960x540")))
		var ratio := minf(1.0,minf(float(maxi(1,area.size.x-40))/wanted.x,float(maxi(1,area.size.y-80))/wanted.y))
		var size := Vector2i(Vector2(wanted)*ratio)
		DisplayServer.window_set_size(size)
		DisplayServer.window_set_position(area.position+Vector2i(Vector2(area.size-size)*0.5))
