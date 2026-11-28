extends RefCounted
# Disk I/O only; JSON payload bytes are hashed, RNG states are decimal strings.
const PATH := "user://shadowfall_save_v1.json"
const SETTINGS := "user://shadowfall_settings_v1.json"
const VERSION := 1
const LIMIT := 4194304
static var pending: Dictionary = {}
static var new_difficulty := "normal"

static func read_one(path: String, kind: String) -> Dictionary:
	if not FileAccess.file_exists(path): return {}
	var file := FileAccess.open(path, FileAccess.READ)
	if file == null: return {}
	if file.get_length() > LIMIT:
		file.close()
		return {}
	var parser := JSON.new()
	var error := parser.parse(file.get_as_text())
	file.close()
	if error != OK: return {}
	var envelope = parser.data
	if not envelope is Dictionary or envelope.get("version") != VERSION or envelope.get("kind") != kind: return {}
	var body = envelope.get("payload")
	if not body is String or envelope.get("sha256") != body.sha256_text(): return {}
	if parser.parse(body) != OK: return {}
	var data = parser.data
	return data if data is Dictionary else {}

static func read(path: String, kind: String, validator: Callable) -> Dictionary:
	for candidate in [path, path + ".bak"]:
		var data := read_one(candidate, kind)
		if not data.is_empty() and validator.call(data):
			return {"data":data,"backup":candidate != path}
	return {}

static func _remove(path: String) -> bool:
	return not FileAccess.file_exists(path) or DirAccess.remove_absolute(ProjectSettings.globalize_path(path)) == OK

static func _rename(source: String, destination: String) -> bool:
	return DirAccess.rename_absolute(ProjectSettings.globalize_path(source), ProjectSettings.globalize_path(destination)) == OK

static func write(path: String, kind: String, data: Dictionary, validator: Callable) -> bool:
	if not validator.call(data): return false
	var body := JSON.stringify(data,"",true,true)
	var encoded := JSON.stringify({"version":VERSION,"kind":kind,"payload":body,"sha256":body.sha256_text()})
	if encoded.to_utf8_buffer().size() > LIMIT: return false
	var temporary := path + ".tmp"
	var file := FileAccess.open(temporary, FileAccess.WRITE)
	if file == null: return false
	file.store_string(encoded)
	file.flush()
	var ok := file.get_error() == OK
	file.close()
	if not ok or not validator.call(read_one(temporary,kind)): return false
	# Keep the last verified primary, never rotate a corrupt primary over backup.
	if FileAccess.file_exists(path):
		var prior := read_one(path,kind)
		if not prior.is_empty() and validator.call(prior):
			if not _remove(path+".bak") or not _rename(path,path+".bak"): return false
		elif not _remove(path): return false
	return _rename(temporary,path)

static func valid_settings(data: Dictionary) -> bool:
	var volume = data.get("volume")
	return (volume is int or volume is float) and is_finite(float(volume)) and volume == floorf(float(volume)) and volume >= 0 and volume <= 100 and data.get("muted") is bool and data.get("fullscreen",false) is bool and data.get("resolution","960x540") in ["960x540","1280x720","1600x900"]

static func settings(path: String = SETTINGS) -> Dictionary:
	var result := read(path,"settings",valid_settings)
	var defaults := {"volume":65,"muted":false,"fullscreen":false,"resolution":"960x540"}
	defaults.merge(result.get("data",{}),true)
	return defaults
