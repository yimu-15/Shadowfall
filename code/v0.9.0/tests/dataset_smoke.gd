extends SceneTree
const Fixture = preload("res://tools/research/equivalence_fixture.gd")
const DS = preload("res://tools/research/dataset_fixture.gd")
const Pair = preload("res://tools/research/record_pair.gd")
const WorldScene = preload("res://scenes/ending_adventure.tscn")
const World = preload("res://scripts/world/forest.gd")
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
func make_world():
	var w = WorldScene.instantiate()
	w.smoke_mode = true
	root.add_child(w)
	w.sound_bank.set_muted(true)
	return w
func _run() -> void:
	paused = true
	var capture_script: Script = load("res://tools/research_dataset_capture.gd")
	check(capture_script != null and capture_script.can_instantiate(),"capture compiles")
	var fixture = make_world()
	check(not DS.setup(fixture,-1,5,true),"invalid context rejected")
	check(not DS.setup(fixture,75,6,true),"invalid total rejected")
	check(fixture.inventory.first_empty() == 0 and fixture.inventory.gold == 0,"invalid setup leaves bag unchanged")
	fixture.free()
	check(DS.indices("smoke").size()==15 and DS.indices("formal").size()==75 and DS.indices("bad").is_empty(),"profile sizes")
	check(DS.hp(74)==99 and DS.hp(75)==10 and DS.hp(89)==24,"nonoverlapping HP contexts")
	for index in [0,74,89]:
		var gold: int = DS.gold(index)
		for total in Fixture.POTION_TOTALS:
			var a = make_world()
			var b = make_world()
			var pa: bool = DS.setup(a,index,total,true)
			var pb: bool = DS.setup(b,index,total,false)
			check(pa and pb,"two legal hidden fixtures")
			check(a.player.stats.hp == DS.hp(index) and b.player.stats.hp == DS.hp(index) and a.inventory.gold == b.inventory.gold and a.inventory.potion_count() == b.inventory.potion_count() and a.inventory.first_empty() == -1 and b.inventory.first_empty() == -1,"equal gold total and full occupancy")
			check(a.inventory.slots != b.inventory.slots and a.inventory.quantity(0)==2 and b.inventory.quantity(0)==5,"different hidden stack allocation")
			check(a.inventory.can_accept("health_potion") and not b.inventory.can_accept("health_potion"),"opposite capacity eligibility")
			a.player.global_position = World.MERCHANT
			b.player.global_position = World.MERCHANT
			var open_a: bool = a.try_interact()
			var open_b: bool = b.try_interact()
			check(open_a and open_b and a.shop_row == 0 and b.shop_row == 0,"same actual merchant and selected request")
			var ra = Pair.new()
			var rb = Pair.new()
			a.gateway.observation_event.connect(ra.on_request)
			a.gateway.truth_record.connect(ra.on_truth)
			b.gateway.observation_event.connect(rb.on_request)
			b.gateway.truth_record.connect(rb.on_truth)
			a.gateway.enabled = true
			b.gateway.enabled = true
			var before_a: Dictionary = a.state_snapshot()
			var before_b: Dictionary = b.state_snapshot()
			var rng_a: Array[String] = rng(a)
			var rng_b: Array[String] = rng(b)
			var ok_a: bool = a.try_buy(0)
			var ok_b: bool = b.try_buy(0)
			check(ok_a and not ok_b,"opposite real purchase outcomes")
			check(a.inventory.gold == gold-10 and a.inventory.potion_count() == total+1 and a.inventory.quantity(0)==3,"positive commits exact gold and potion")
			check(b.state_snapshot()==before_b,"negative preserves all authoritative state")
			check(ra.valid() and rb.valid() and Pair.public_action(ra.requests[0])==Pair.public_action(rb.requests[0]) and ra.truths[0]["true_outcome"]==true and rb.truths[0]["true_outcome"]==false,"identical requests and opposite gateway truth")
			var before_mask: Dictionary = a.state_snapshot()
			var mask: Node2D = Fixture.new()
			a.add_child(mask)
			check(before_mask==a.state_snapshot() and rng_a==rng(a) and rng_b==rng(b) and before_a["gold"]==gold,"mask and transactions preserve RNG and mask preserves committed state")
			a.free()
			b.free()
	print("SHADOWFALL_DATASET: %s failures=%d checks=%d" % ["PASS" if failures==0 else "FAIL",failures,checks])
	quit(0 if failures==0 else 1)
