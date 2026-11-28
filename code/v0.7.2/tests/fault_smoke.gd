extends SceneTree
const Fault = preload("res://tools/research/fault_layer.gd")
const Pair = preload("res://tools/research/record_pair.gd")
const WorldScene = preload("res://scenes/ending_adventure.tscn")
var checks: int = 0
var failures: int = 0
func _initialize() -> void:
	call_deferred("_run")
func check(ok: bool, name: String) -> void:
	checks += 1
	if ok:
		print("PASS: ",name)
	else:
		failures += 1
		printerr("FAIL: ",name)
func _run() -> void:
	var overlay = Fault.new()
	check(Fault.MODES.size() == 9 and Fault.MODES[0] == "clean","eight faults and clean control")
	check(not overlay.configure("unknown",0,0),"unknown fault rejected")
	check(not overlay.configure("stale_frame",0,0),"missing replay frame rejected")
	check(not overlay.configure("clean",-1,0),"invalid metadata rejected")
	overlay.free()
	var img: Image = Image.create(960,540,false,Image.FORMAT_RGB8)
	img.fill(Color.BLACK)
	for mode in Fault.MODES:
		for positive in [true,false]:
			var w = WorldScene.instantiate()
			w.smoke_mode = true
			root.add_child(w)
			w.sound_bank.set_muted(true)
			w.inventory.gold = 40 if positive else 0
			w.player.global_position = Vector2(105,107)
			var opened: bool = w.try_interact()
			var p = Pair.new()
			w.gateway.observation_event.connect(p.on_request)
			w.gateway.truth_record.connect(p.on_truth)
			w.gateway.enabled = true
			var ok: bool = w.try_buy(0)
			check(opened and ok == positive and p.valid() and bool(p.truths[0]["true_outcome"]) == positive,mode+" actual transaction")
			var state: Dictionary = w.state_snapshot()
			var rng: Array[String] = [str(w.rng.state),str(w.loot_rng.state),str(w.player.combat_rng.state)]
			var view = Fault.new()
			w.add_child(view)
			check(view.configure(mode,40 if positive else 0,0,img) and view.mode == mode,mode+" config")
			check(state == w.state_snapshot() and rng == [str(w.rng.state),str(w.loot_rng.state),str(w.player.combat_rng.state)] and p.valid(),mode+" state RNG event unchanged")
			w.free()
	print("SHADOWFALL_FAULT: %s failures=%d checks=%d" % ["PASS" if failures==0 else "FAIL",failures,checks])
	quit(0 if failures==0 else 1)
