extends Node
## Autoload `Sound`: plays the sounds of the game by their event name (GDD: Audio). A sound is a file
## `assets/audio/<event>_<variant>.ogg`; an event without a file is silent.

## Something was played; for tests.
signal played(event: StringName)

const FOLDER := "res://assets/audio/"
const MAX_VARIANTS := 9
## Bus -> how many sounds it plays at once. When it is full the quietest one stops.
const VOICES := {&"Interface": 4, &"Combat": 24, &"World": 12, &"Ambience": 3}
## The start of an event name -> its bus. Everything else belongs to the world.
const BUS_OF := {"ui": &"Interface", "weapon": &"Combat", "impact": &"Combat", "death": &"Combat", "collapse": &"Combat",
	"ambience": &"Ambience"}
## How far beyond the edge of the view a sound can still be heard, in metres.
const REACH := 40.0
## The same event is not played twice within this time: thirty rifles in one tick are one salvo.
const REPEAT_MSEC := 45
const PITCH_SPREAD := 0.06
## In dB. A battle leaves room for the interface, and the limiter catches the moments when all fire at once.
const BATTLE_LEVEL := -5.0
const CEILING := -1.0

var _variants := {}
var _voices := {}
var _last_played := {}


func _ready() -> void:
	for bus: StringName in VOICES:
		AudioServer.add_bus()
		AudioServer.set_bus_name(AudioServer.bus_count - 1, bus)
		var voices: Array[Node] = []
		for i in VOICES[bus]:
			var voice: Node = AudioStreamPlayer.new() if bus == &"Interface" else _voice_in_the_world()
			voice.bus = bus
			voices.append(voice)
			add_child(voice)
		_voices[bus] = voices
	AudioServer.set_bus_volume_db(AudioServer.get_bus_index(&"Combat"), BATTLE_LEVEL)
	var limiter := AudioEffectHardLimiter.new()
	limiter.ceiling_db = CEILING
	AudioServer.add_bus_effect(0, limiter)
	# The interface is heard while the match is paused.
	for voice: Node in _voices[&"Interface"]:
		voice.process_mode = PROCESS_MODE_ALWAYS
	Settings.changed.connect(_apply_settings)
	_apply_settings()
	get_tree().node_added.connect(_on_node_added)


func _exit_tree() -> void:
	stop_all()
	_variants.clear()


func stop_all() -> void:
	for voices: Array in _voices.values():
		for voice: Node in voices:
			voice.stop()
			voice.stream = null


## A sound of the interface, the same wherever the player looks.
func play(event: StringName) -> void:
	var stream := stream_of(event)
	if stream != null and _is_due(event):
		_start(event, stream, 0.0)


## A sound at a place in the match: full in the middle of the view, gone REACH beyond its edge.
func play_at(event: StringName, at: Vector3) -> void:
	var stream := stream_of(event)
	var loudness := loudness_at(at)
	if stream == null or loudness <= 0.0 or not _is_due(event):
		return
	var voice := _start(event, stream, linear_to_db(loudness))
	if voice != null:
		voice.global_position = at


## 0 to 1.
func loudness_at(at: Vector3) -> float:
	var camera := get_viewport().get_camera_3d()
	if camera == null:
		return 0.0
	var forward := -camera.global_basis.z
	var height := camera.global_position.y
	if forward.y >= -0.05 or height <= 0.0:
		return 0.0
	var distance := height / -forward.y
	var middle := camera.global_position + forward * distance
	var view := get_viewport().get_visible_rect().size
	var edge := distance * tan(deg_to_rad(camera.fov) * 0.5) * view.x / view.y
	var away := Vector2(at.x - middle.x, at.z - middle.z).length()
	return pow(clampf(1.0 - away / (edge + REACH), 0.0, 1.0), 1.5)


## A random variant of the event, or null when it has no file.
func stream_of(event: StringName) -> AudioStream:
	if not _variants.has(event):
		var found: Array[AudioStream] = []
		for i in range(1, MAX_VARIANTS + 1):
			var path := "%s%s_%d.ogg" % [FOLDER, event, i]
			if not ResourceLoader.exists(path):
				break
			found.append(load(path))
		_variants[event] = found
	return _variants[event].pick_random() if not _variants[event].is_empty() else null


static func bus_of(event: StringName) -> StringName:
	return BUS_OF.get(event.get_slice("_", 0), &"World")


func _is_due(event: StringName) -> bool:
	var now := Time.get_ticks_msec()
	if now - _last_played.get(event, -REPEAT_MSEC) < REPEAT_MSEC:
		return false
	_last_played[event] = now
	return true


# The voice that plays it, or null when all are busy with louder sounds.
func _start(event: StringName, stream: AudioStream, volume: float) -> Node:
	var quietest: Node = null
	for voice: Node in _voices[bus_of(event)]:
		if not voice.playing:
			quietest = voice
			break
		if quietest == null or voice.volume_db < quietest.volume_db:
			quietest = voice
	if quietest.playing and quietest.volume_db > volume:
		return null
	quietest.stream = stream
	quietest.volume_db = volume
	quietest.pitch_scale = 1.0 if bus_of(event) == &"Interface" else randf_range(1.0 - PITCH_SPREAD, 1.0 + PITCH_SPREAD)
	quietest.play()
	played.emit(event)
	return quietest


# Godot only decides between left and right; how loud a place is depends on the view, not on the high camera.
static func _voice_in_the_world() -> AudioStreamPlayer3D:
	var voice := AudioStreamPlayer3D.new()
	voice.attenuation_model = AudioStreamPlayer3D.ATTENUATION_DISABLED
	voice.attenuation_filter_db = 0.0
	return voice


func _on_node_added(node: Node) -> void:
	if node is BaseButton:
		node.pressed.connect(play.bind(&"ui_click"))


func _apply_settings() -> void:
	AudioServer.set_bus_volume_db(0, linear_to_db(Settings.value(&"volume") / 100.0))
	AudioServer.set_bus_volume_db(AudioServer.get_bus_index(&"Interface"), linear_to_db(Settings.value(&"interface_volume") / 100.0))
