extends SceneTree
const Capture = preload("res://tools/research_semantic_holdout.gd")
const Gateway = preload("res://scripts/experiment/research_gateway.gd")
var checks: int = 0
var failures: int = 0

func _initialize() -> void:
	call_deferred("_run")

func expect(ok: bool, description: String) -> void:
	checks += 1
	if not ok:
		failures += 1
		printerr("SF_SEM_RECORDER_FAIL: ",description)

func make_recorder(kind: String, payload: Dictionary, outcome: bool):
	var r = Capture.SemanticRecorder.new()
	r.expected_action = {"type":kind,"payload":payload.duplicate(true)}
	var g = Gateway.new()
	g.enabled = true
	g.observation_event.connect(r.on_request)
	g.truth_record.connect(r.on_truth)
	var aid: int = g.begin_action(kind,payload)
	g.record_truth(aid,outcome,{})
	g.free()
	return r

func _run() -> void:
	for slot in [0,3,2,6]:
		for kind in ["buy","sell","equip","use_potion"]:
			var payload: Dictionary = {"shop_row":0} if kind == "buy" else ({"slot":slot,"quick":false} if kind == "use_potion" else {"slot":slot})
			for outcome in [false,true]:
				var rec = make_recorder(kind,payload,outcome)
				expect(rec.valid() and Capture.SemanticRecorder.action(rec.requests[0]) == rec.expected_action,"valid %s slot=%s outcome=%s" % [kind,slot,outcome])
	for slot in [-1,1,4,5,7,12]:
		for kind in ["sell","equip","use_potion"]:
			var payload: Dictionary = {"slot":slot,"quick":false} if kind == "use_potion" else {"slot":slot}
			expect(not make_recorder(kind,payload,false).valid(),"invalid slot")
	var invalid: Array[Dictionary] = [
		{"kind":"buy","payload":{"shop_row":1}},
		{"kind":"buy","payload":{"shop_row":0,"extra":1}},
		{"kind":"sell","payload":{"slot":"2"}},
		{"kind":"sell","payload":{"slot":2,"extra":1}},
		{"kind":"equip","payload":{}},
		{"kind":"use_potion","payload":{"slot":2}},
		{"kind":"use_potion","payload":{"slot":2,"quick":true}},
		{"kind":"use_potion","payload":{"slot":2,"quick":0}},
		{"kind":"attack","payload":{"slot":2}}]
	for row in invalid:
		expect(not make_recorder(row["kind"],row["payload"],false).valid(),"malformed request")
	var r = make_recorder("sell",{"slot":2},false)
	r.expected_action = {"type":"sell","payload":{"slot":6}}
	expect(not r.valid(),"wrong scheduled target")
	r = make_recorder("sell",{"slot":2},false)
	r.truths[0]["action_id"] = 99
	expect(not r.valid(),"mismatched action IDs")
	r = make_recorder("sell",{"slot":2},false)
	r.truths[0]["true_outcome"] = 0
	expect(not r.valid(),"non-boolean outcome")
	r = make_recorder("sell",{"slot":2},false)
	r.requests.append(r.requests[0].duplicate(true))
	expect(not r.valid(),"duplicate request")
	r = make_recorder("sell",{"slot":2},false)
	r.truths.clear()
	expect(not r.valid(),"missing truth")
	if failures != 0:
		printerr("SF_SEM_RECORDER_TEST: FAIL checks=",checks," failures=",failures)
		quit(1)
		return
	print("SF_SEM_RECORDER_TEST: PASS checks=",checks)
	quit(0)
