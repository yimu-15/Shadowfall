extends SceneTree
const Q = preload("res://tools/research/query_ui.gd")
const Fixture = preload("res://tools/research/equivalence_fixture.gd")
const World = preload("res://scripts/world/forest.gd")
const WorldScene = preload("res://scenes/ending_adventure.tscn")
const Pair = preload("res://tools/research/record_pair.gd")
var checks: int = 0
var failures: int = 0
func _initialize() -> void:
	call_deferred("_run")
func check(ok: bool, label: String) -> void:
	checks += 1
	if ok:
		print("PASS: ",label)
	else:
		failures += 1
		printerr("FAIL: ",label)
func rng(w) -> Array[String]:
	return [str(w.rng.state),str(w.loot_rng.state),str(w.player.combat_rng.state)]
func _run() -> void:
	paused = true
	var capture_script: Script = load("res://tools/research_active_capture.gd")
	check(capture_script != null and capture_script.can_instantiate(),"capture script compiles")
	check(Q.MODES.size()==5 and Q.QUERIES.size()==2,"protocol size")
	for mode in Q.MODES:
		check(Q.persistent(mode,"inspect_bag")== (mode=="bag_persistent" or mode=="global_persistent"),"bag persistence "+mode)
		check(Q.persistent(mode,"refresh_shop")== (mode=="shop_persistent" or mode=="global_persistent"),"shop persistence "+mode)
	for total in Fixture.POTION_TOTALS:
		for positive in [true,false]:
			var w = WorldScene.instantiate()
			w.smoke_mode = true
			root.add_child(w)
			w.sound_bank.set_muted(true)
			check(Fixture.prepare(w,40,total,positive),"legal fixture")
			w.inventory.gold = Q.gold(0)
			w.player.global_position = World.MERCHANT
			check(w.try_interact() and Q.in_shop(w),"real shop opened")
			var recorder = Pair.new()
			w.gateway.observation_event.connect(recorder.on_request)
			w.gateway.truth_record.connect(recorder.on_truth)
			w.gateway.enabled = true
			var bought: bool = w.try_buy(0)
			check(bought==positive and recorder.valid(),"actual transaction")
			var committed: Dictionary = w.state_snapshot()
			var r: Array[String] = rng(w)
			check(not Q.press(w,&"bag_use"),"unsafe action rejected")
			await process_frame
			check(Q.inspect_bag(w),"normal T handler opens bag")
			check(w.state_snapshot()==committed and rng(w)==r and recorder.valid(),"bag query preserves state and events")
			await process_frame
			check(Q.restore_shop(w),"normal T handler returns shop")
			await process_frame
			check(Q.refresh_shop(w),"normal B handler and merchant interaction refresh shop")
			check(w.state_snapshot()==committed and rng(w)==r and recorder.valid(),"refresh preserves state and events")
			w.free()
			await process_frame
	print("SHADOWFALL_ACTIVE_QUERY: %s failures=%d checks=%d" % ["PASS" if failures==0 else "FAIL",failures,checks])
	quit(0 if failures==0 else 1)
