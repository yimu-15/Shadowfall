extends Node
# Cosmetic local audio; bounded voices, no gameplay RNG or research payloads.
const CUES := {
	"swing": preload("res://assets/audio/swing.wav"),
	"hit": preload("res://assets/audio/hit.wav"),
	"critical": preload("res://assets/audio/critical.wav"),
	"hurt": preload("res://assets/audio/hurt.wav"),
	"roll": preload("res://assets/audio/roll.wav"),
	"nova": preload("res://assets/audio/nova.wav"),
	"bolt": preload("res://assets/audio/bolt.wav"),
	"thunder": preload("res://assets/audio/thunder.wav"),
	"fire": preload("res://assets/audio/fire.wav"),
	"drain": preload("res://assets/audio/drain.wav"),
	"wave": preload("res://assets/audio/wave.wav"),
	"pickup": preload("res://assets/audio/pickup.wav"),
	"level": preload("res://assets/audio/level.wav"),
	"confirm": preload("res://assets/audio/confirm.wav"),
	"defeat": preload("res://assets/audio/defeat.wav"),
	"enemy_down": preload("res://assets/audio/enemy_down.wav")
}
const SKILL_CUES := ["nova","bolt","thunder","fire","drain","wave"]
const MAX_VOICES := 8
var voices: Array[AudioStreamPlayer] = []
var muted := false
var volume_percent := 65
var request_count := 0
var last_cue := ""
var cursor := 0

func _ready() -> void:
	for i in range(MAX_VOICES):
		var voice := AudioStreamPlayer.new()
		add_child(voice)
		voices.append(voice)
	_apply_volume()

func _apply_volume() -> void:
	for voice in voices:
		voice.volume_db = linear_to_db(maxf(0.001, volume_percent / 100.0))
		if muted or volume_percent == 0:
			voice.stop()

func set_muted(value: bool) -> void:
	muted = value
	_apply_volume()

func set_volume_percent(value: int) -> void:
	volume_percent = clampi(value, 0, 100)
	_apply_volume()

func stop_all() -> void:
	for voice in voices:
		voice.stop()

func play_cue(id: String) -> bool:
	if muted or volume_percent == 0 or not CUES.has(id) or voices.is_empty():
		return false
	request_count += 1
	last_cue = id
	# Headless validates routing and resources, not audible playback.
	if DisplayServer.get_name() == "headless":
		return true
	var selected: AudioStreamPlayer = null
	for voice in voices:
		if not voice.playing:
			selected = voice
			break
	if selected == null:
		selected = voices[cursor]
		cursor = (cursor + 1) % voices.size()
	selected.stop()
	selected.stream = CUES[id]
	selected.play()
	return true
