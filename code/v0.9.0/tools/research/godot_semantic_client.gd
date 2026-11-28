extends Node
# Localhost only. One request at a time; never resubmit a game action.
const BASE := "http://127.0.0.1:8765"
const FREEZE := "6f15e0ae32d4ba39c00f4860c5d9b294171e5e6f52dde40aa213f86629e4e5fa"
const API_SHA := "325c6c4154722f0f9c04e3ca2dea6c56f9d42ebe35821927a0bd9b06ebd483ed"
const LIVE_SHA := "046f7d78008520b5fd11a343d4aae2bfaf277d66e6046d470c12babe8bcbbad7"
const INITIAL: Array[String] = ["pre_bag", "pre_shop", "post_shop"]
var http: HTTPRequest
var sid: String = ""
var accepted: Array[String] = []
var status: Dictionary = {}
var last_error: String = ""
var http_us: int = 0
var requests: int = 0

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	http = HTTPRequest.new()
	http.process_mode = Node.PROCESS_MODE_ALWAYS
	http.timeout = 10.0
	http.body_size_limit = 65536
	http.max_redirects = 0
	add_child(http)

func send_json(method: HTTPClient.Method, path: String, media: String, body: PackedByteArray, expected: int) -> Dictionary:
	var headers: PackedStringArray = PackedStringArray(["Accept: application/json"])
	if not media.is_empty():
		headers.append("Content-Type: " + media)
	var start: int = Time.get_ticks_usec()
	var err: int = http.request_raw(BASE + path, headers, method, body)
	if err != OK:
		last_error = "request start: %d" % err
		return {}
	var result: Array = await http.request_completed
	http_us += Time.get_ticks_usec() - start
	requests += 1
	if int(result[0]) != HTTPRequest.RESULT_SUCCESS or int(result[1]) != expected:
		last_error = "transport=%d HTTP=%d" % [int(result[0]),int(result[1])]
		return {}
	var parsed: Variant = JSON.parse_string(result[3].get_string_from_utf8())
	if typeof(parsed) != TYPE_DICTIONARY:
		last_error = "invalid JSON response"
		return {}
	return parsed

static func valid_id(value: Variant) -> bool:
	if typeof(value) != TYPE_STRING or value.length() != 32:
		return false
	for i in range(value.length()):
		if not "0123456789abcdef".contains(value.substr(i,1)):
			return false
	return true

static func integer(value: Variant, expected: int) -> bool:
	return typeof(value) in [TYPE_INT, TYPE_FLOAT] and value == expected

static func string_equals(value: Variant, expected: String) -> bool:
	return typeof(value) == TYPE_STRING and value == expected

static func valid_status(s: Dictionary, id: String, history: Array) -> bool:
	for key in ["session_id","frames","bag_queries","shop_queries","prebag_reads","observation_cost","processing_ns","state","action","next_frame"]:
		if not s.has(key):
			return false
	if not valid_id(id) or not string_equals(s.get("session_id"), id) or typeof(s.get("frames")) != TYPE_ARRAY:
		return false
	var frames: Array = s["frames"]
	if history.size() > 5 or frames.size() != history.size():
		return false
	for i in range(history.size()):
		if typeof(history[i]) != TYPE_STRING or not string_equals(frames[i], history[i]):
			return false
	for i in range(mini(history.size(),3)):
		if not string_equals(history[i], INITIAL[i]):
			return false
	for i in range(3,history.size()):
		if history[i] not in ["inspect_bag","refresh_shop"] or history.count(history[i]) != 1:
			return false
	var b: int = int(history.has("inspect_bag"))
	var q: int = int(history.has("refresh_shop"))
	var pre: int = int(history.has("pre_bag"))
	if not integer(s.get("bag_queries"),b) or not integer(s.get("shop_queries"),q) or not integer(s.get("prebag_reads"),pre):
		return false
	var cost: Variant = s.get("observation_cost")
	var elapsed: Variant = s.get("processing_ns")
	if typeof(cost) not in [TYPE_INT,TYPE_FLOAT] or not is_finite(float(cost)) or not is_equal_approx(float(cost),0.03*(b+pre)+0.08*q):
		return false
	if typeof(elapsed) not in [TYPE_INT,TYPE_FLOAT] or not is_finite(float(elapsed)) or float(elapsed) < 0:
		return false
	if string_equals(s.get("state"), "done"):
		return history.size() >= 3 and typeof(s.get("next_frame")) == TYPE_NIL and (integer(s.get("action"),0) or integer(s.get("action"),1) or integer(s.get("action"),2))
	if not string_equals(s.get("state"), "waiting") or typeof(s.get("action")) != TYPE_NIL:
		return false
	var next: Variant = s.get("next_frame")
	if typeof(next) != TYPE_STRING:
		return false
	if history.size() < 3:
		return string_equals(next, INITIAL[history.size()])
	return next in ["inspect_bag","refresh_shop"] and not history.has(next)

func health() -> bool:
	var s: Dictionary = await send_json(HTTPClient.METHOD_GET,"/health","",PackedByteArray(),200)
	var sources: Variant = s.get("source_sha256")
	if not string_equals(s.get("status"), "ok") or not string_equals(s.get("protocol"), "sf-p6-002-api-v1") or not string_equals(s.get("freeze_sha256"), FREEZE) or typeof(sources) != TYPE_DICTIONARY or not string_equals(sources.get("semantic_api.py"), API_SHA) or not string_equals(sources.get("live_semantic.py"), LIVE_SHA):
		last_error = "health/provenance mismatch: " + last_error
		return false
	return true

func begin(action: Dictionary) -> bool:
	if not sid.is_empty():
		last_error = "session already open"
		return false
	accepted.clear()
	status.clear()
	requests = 0
	http_us = 0
	last_error = ""
	var body: Dictionary = {"action":action,"rep":"constraint_vector","policy":"active_gate","prior":"uniform_p0.5","cost_id":0}
	var s: Dictionary = await send_json(HTTPClient.METHOD_POST,"/v1/sessions","application/json",JSON.stringify(body).to_utf8_buffer(),201)
	if valid_id(s.get("session_id")):
		sid = s["session_id"]
	if not valid_status(s,sid,accepted):
		last_error = "create status invalid: " + last_error
		return false
	status = s
	return true

func submit(frame: String, data: PackedByteArray) -> bool:
	if status.get("state") != "waiting" or status.get("next_frame") != frame or data.is_empty() or data.size() > 4194304:
		last_error = "invalid local frame"
		return false
	var s: Dictionary = await send_json(HTTPClient.METHOD_PUT,"/v1/sessions/"+sid+"/frames/"+frame,"image/png",data,200)
	var history: Array[String] = accepted.duplicate()
	history.append(frame)
	if not valid_status(s,sid,history) or float(s.get("processing_ns",0)) < float(status.get("processing_ns",0)):
		last_error = "frame status invalid: " + last_error
		return false
	accepted = history
	status = s
	return true

func release() -> bool:
	if sid.is_empty():
		return true
	var old: String = sid
	var s: Dictionary = await send_json(HTTPClient.METHOD_DELETE,"/v1/sessions/"+old,"",PackedByteArray(),200)
	sid = ""
	return string_equals(s.get("session_id"), old) and typeof(s.get("state")) == TYPE_STRING and s.get("state") in ["done","cancelled","error"]
