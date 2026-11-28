extends SceneTree
const Pair = preload("res://tools/research/record_pair.gd")
const WorldScene = preload("res://scenes/ending_adventure.tscn")
const Capture = preload("res://tools/research_capture.gd")
var checks: int = 0
var failures: int = 0
func _initialize() -> void:
	call_deferred("_run")
func check(ok: bool, name: String) -> void:
	checks+=1
	if ok: print("PASS: ",name)
	else:
		failures+=1
		printerr("FAIL: ",name)
func _run() -> void:
	var p = Pair.new()
	var a: Dictionary={"action_id":1,"action_type":"buy","payload":{"shop_row":0,"true_outcome":true,"seed":1729},"timestamp_ms":12}
	var b: Dictionary={"action_id":1,"true_outcome":false,"state":{"gold":0}}
	check(not p.valid(),"empty pair rejected")
	p.on_request(a)
	check(not p.valid(),"missing truth rejected")
	p.on_truth(b)
	check(p.valid(),"false outcome is valid pair")
	check(Pair.public_action(a)=={"type":"buy","payload":{"shop_row":0}},"buy allowlist strips private extras")
	a["payload"]["shop_row"]=9
	b["state"]["gold"]=99
	check(p.requests[0]["payload"]["shop_row"]==0 and p.truths[0]["state"]["gold"]==0,"signal data copied")
	p.truths[0]["action_id"]=2
	check(not p.valid(),"mismatched ID rejected")
	p.truths[0]["action_id"]=1
	p.on_truth(b)
	check(not p.valid(),"duplicate truth rejected")
	check(Pair.public_action({"action_type":"unknown","payload":{}}).is_empty(),"unknown action rejected")
	check(Pair.public_action({"action_type":"equip","payload":{"slot":"0"}}).is_empty(),"invalid slot type rejected")
	check(Pair.public_action({"action_type":"attack","payload":{"aim_x":1.0,"aim_y":0.0}})=={"type":"attack","payload":{"aim_x":1.0,"aim_y":0.0}},"attack allowlist")
	check(Pair.public_action({"action_type":"attack","payload":{"aim_x":INF,"aim_y":0.0}}).is_empty(),"nonfinite aim rejected")
	var img: Image=Image.create(1,1,false,Image.FORMAT_RGB8)
	img.fill(Color.BLACK)
	check(Pair.rgb_hash(img)=="709e80c88487a2411e1ee4dfb9f22a861492d20c4765150c0c794abd70f8147c","RGB hash fixture")
	var capture_script: Script = load("res://tools/research_capture.gd")
	check(capture_script != null and capture_script.can_instantiate(), "capture script compiles")
	var w = WorldScene.instantiate()
	w.smoke_mode=true
	root.add_child(w)
	check(not w.gateway.enabled and not w.has_method("save_checkpoint"),"research fixture cannot write checkpoints")
	var real = Pair.new()
	w.gateway.observation_event.connect(real.on_request)
	w.gateway.truth_record.connect(real.on_truth)
	w.player.global_position=Vector2(105,107)
	check(w.try_interact(),"real merchant opens")
	w.gateway.enabled=true
	check(not w.try_buy(0) and real.valid() and not real.truths[0]["true_outcome"],"real rejected purchase pair")
	w.free()
	print("SHADOWFALL_RESEARCH: %s failures=%d checks=%d" % ["PASS" if failures==0 else "FAIL",failures,checks])
	quit(0 if failures==0 else 1)
