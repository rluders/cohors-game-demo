class_name BuildingFire
extends Node3D
## Fire and smoke on a badly damaged building (VFX-FIR-01), until it is repaired or destroyed.

const THRESHOLD := 0.35
## Size of the pack's fire on a building one cell wide.
const SCALE := 0.2
## Fires that also light their surroundings.
const MAX_LIGHTS := 4

static var _lights := 0

var _building: GameBuilding
var _fire: Node3D
var _is_lit := false


static func attach(building: GameBuilding) -> void:
	var fire := BuildingFire.new()
	fire._building = building
	building.add_child(fire)
	building.health.on_damage.connect(func(_amount: int) -> void: fire._update())


func _ready() -> void:
	set_process(false)


# Only runs while it burns: Cohors has no signal for repairs.
func _process(_delta: float) -> void:
	_update()


func _update() -> void:
	var health := _building.health
	var burns := _building.is_completed and health.is_alive() and health.current_health < health.max_health * THRESHOLD
	if burns == (_fire != null):
		return
	if burns:
		_light_up()
	else:
		_put_out()
	set_process(_fire != null)


func _light_up() -> void:
	_fire = EffectPacks.instantiate(EffectPacks.FIRE)
	var is_from_pack := _fire != null
	if not is_from_pack:
		if not EffectPacks.is_drawing():
			return
		_fire = Explosion.smoke_column(_building.data.footprint.x * 0.45)
	else:
		_fire.scale = Vector3.ONE * SCALE * _building.data.footprint.x
		# A thousand sparks each, and a distortion that reads the screen again: too much for a base on fire.
		for part: String in ["Sparkles Handler", "Heat Distortion"]:
			if _fire.has_node(part):
				_fire.get_node(part).free()
		if _lights < MAX_LIGHTS:
			_lights += 1
			_is_lit = true
		elif _fire.has_node("Light"):
			_fire.get_node("Light").free()
	var width := float(_building.data.footprint.x)
	_fire.position = Vector3(width * 0.12, width * 0.38, width * 0.12) if is_from_pack else Vector3(0, width * 0.6, 0)
	add_child(_fire)


func _put_out() -> void:
	_fire.queue_free()
	_fire = null
	_release_light()


func _exit_tree() -> void:
	_release_light()


func _release_light() -> void:
	if _is_lit:
		_lights -= 1
		_is_lit = false
