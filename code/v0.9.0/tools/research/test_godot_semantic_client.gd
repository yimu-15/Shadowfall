extends SceneTree
const C = preload("res://tools/research/godot_semantic_client.gd")
const SID := "0123456789abcdef0123456789abcdef"
var checks: int = 0
var errors: int = 0

func check(ok: bool, name: String) -> void:
	checks += 1
	if not ok:
		errors += 1
		printerr("FAIL: ",name)

func response(history: Array, next: Variant, act: Variant = null) -> Dictionary:
	var b: int = int(history.has("inspect_bag"))
	var s: int = int(history.has("refresh_shop"))
	var pre: int = int(history.has("pre_bag"))
	return {"session_id":SID,"state":"waiting" if act == null else "done","action":act,"next_frame":next,"frames":history.duplicate(),"bag_queries":b,"shop_queries":s,"prebag_reads":pre,"observation_cost":0.03*(pre+b)+0.08*s,"processing_ns":1000}

func _initialize() -> void:
	check(C.valid_id(SID),"sid valid")
	check(not C.valid_id("../x"),"sid traversal")
	check(not C.valid_id(123),"sid type")
	check(not C.valid_id(SID.to_upper()),"sid case")
	var paths: Array = [[],["pre_bag"],["pre_bag","pre_shop"],["pre_bag","pre_shop","post_shop"]]
	for i in range(3):
		check(C.valid_status(response(paths[i],C.INITIAL[i]),SID,paths[i]),"initial %d"%i)
	var h: Array = paths[3]
	for q in ["inspect_bag","refresh_shop"]:
		check(C.valid_status(response(h,q),SID,h),"query start "+q)
		var h1: Array = h+[q]
		var other: String = "refresh_shop" if q == "inspect_bag" else "inspect_bag"
		check(C.valid_status(response(h1,other),SID,h1),"other query "+q)
		check(not C.valid_status(response(h1,q),SID,h1),"duplicate query "+q)
		for a in [0,1,2]:
			check(C.valid_status(response(h1,null,a),SID,h1),"terminal one "+q+str(a))
			var h2: Array = h1+[other]
			check(C.valid_status(response(h2,null,a),SID,h2),"terminal both "+q+str(a))
	for a in [0,1,2]:
		check(C.valid_status(response(h,null,a),SID,h),"terminal initial "+str(a))
	var base: Dictionary = response(h,"inspect_bag")
	for key in ["session_id","frames","bag_queries","shop_queries","prebag_reads","observation_cost","processing_ns","state","action","next_frame"]:
		var bad: Dictionary = base.duplicate(true)
		bad[key] = "invalid"
		check(not C.valid_status(bad,SID,h),"bad field "+key)
	check(not C.valid_status(response([],null,2),SID,[]),"early done")
	check(not C.valid_status(response(h,null,3),SID,h),"illegal action")
	check(not C.valid_status(response(h,null,true),SID,h),"bool action")
	check(not C.valid_status(response(["pre_shop"],"pre_bag"),SID,["pre_shop"]),"wrong order")
	check(not C.valid_status(response(h+["inspect_bag","inspect_bag"],null,2),SID,h+["inspect_bag","inspect_bag"]),"repeated history")
	# Explicit malformed JSON types, including the former String/Array exception.
	for key in ["session_id","frames","bag_queries","shop_queries","prebag_reads","observation_cost","processing_ns","state","action","next_frame"]:
		for value in [[], {}, true]:
			var bad: Dictionary = base.duplicate(true)
			bad[key] = value
			check(not C.valid_status(bad,SID,h),"bad variant "+key+" "+str(typeof(value)))
		if key != "action":
			var null_field: Dictionary = base.duplicate(true)
			null_field[key] = null
			check(not C.valid_status(null_field,SID,h),"null field "+key)
		var missing: Dictionary = base.duplicate(true)
		missing.erase(key)
		check(not C.valid_status(missing,SID,h),"missing field "+key)
	for value in [[], {}, 123]:
		var malformed: Dictionary = base.duplicate(true)
		malformed["frames"][0] = value
		check(not C.valid_status(malformed,SID,h),"bad history element "+str(typeof(value)))
	if errors:
		printerr("SF_GODOT_CLIENT_TEST: FAIL checks=",checks," errors=",errors)
		quit(1)
	else:
		print("SF_GODOT_CLIENT_TEST: PASS checks=",checks)
		quit(0)
