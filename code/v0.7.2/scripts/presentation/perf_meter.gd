extends Node
# Wall-clock frame intervals; no gameplay state, no RNG, no research labels.
const TARGET := 600
var active := false
var samples: Array[float] = []
var last_us: int = 0
var started_us: int = 0
var peak_static: float = 0.0
var region := ""

static func summarize(values: Array) -> Dictionary:
	if values.is_empty(): return {}
	var ordered := values.duplicate()
	ordered.sort()
	var total := 0.0
	for v in ordered:
		total += float(v)
	if total <= 0.0: return {}
	var n := ordered.size()
	return {"frames":n,"mean_ms":total/n,"fps":1000.0*n/total,"p50_ms":ordered[ceili(n*0.50)-1],"p95_ms":ordered[ceili(n*0.95)-1],"p99_ms":ordered[ceili(n*0.99)-1],"max_ms":ordered[-1]}

func start(label: String) -> void:
	samples.clear()
	region = label
	peak_static = 0.0
	last_us = 0
	started_us = 0
	active = true
	print("SF_PERF_START region=",region," frames=",TARGET)

func cancel() -> void:
	if active: print("SF_PERF_CANCEL region=",region)
	active = false
	samples.clear()

func _process(_delta: float) -> void:
	if not active: return
	var now := Time.get_ticks_usec()
	if last_us == 0:
		last_us = now
		started_us = now
		return
	var interval := now-last_us
	last_us = now
	if interval > 0: samples.append(interval/1000.0)
	peak_static = maxf(peak_static,Performance.get_monitor(Performance.MEMORY_STATIC))
	if samples.size() >= TARGET:
		var result := summarize(samples)
		result["start_region"] = region
		result["elapsed_s"] = (now-started_us)/1000000.0
		result["peak_static_mib"] = peak_static/1048576.0
		result["window"] = str(DisplayServer.window_get_size())
		print("SF_PERF ",JSON.stringify(result))
		active = false
