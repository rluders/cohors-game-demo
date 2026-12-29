class_name BulletStreak
extends Node3D
## A bullet on its way: a short streak that flies from the muzzle to the target (VFX-TRC-01). Guns here fire bullets, so
## there is never a line from one end to the other. CombatFx3D stretches this node to the distance: one unit along Z.

## The longest flight in seconds, for a slot of CombatFx3D.
const LONGEST := 0.16
const SPEED := 110.0
const LENGTH := 1.1
const WIDTH := 0.045
const COLOR := Color(1.0, 0.82, 0.45)

static var _mesh: BoxMesh

var _streak: MeshInstance3D
var _flown := 1.0


static func scene() -> PackedScene:
	var root := BulletStreak.new()
	var packed := PackedScene.new()
	packed.pack(root)
	root.free()
	return packed


func _ready() -> void:
	if _mesh == null:
		_mesh = BoxMesh.new()
		_mesh.size = Vector3.ONE
		var material := StandardMaterial3D.new()
		material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		material.albedo_color = COLOR
		_mesh.material = material
	_streak = MeshInstance3D.new()
	_streak.mesh = _mesh
	_streak.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_streak.visible = false
	add_child(_streak)
	set_process(false)


func play() -> void:
	_flown = 0.0
	_place()
	set_process(true)


func stop() -> void:
	_streak.visible = false
	set_process(false)


func _process(delta: float) -> void:
	_flown += delta * SPEED
	_place()


func _place() -> void:
	var distance := maxf(global_basis.z.length(), 0.01)
	var tail := clampf(_flown / distance, 0.0, 1.0)
	var head := clampf((_flown + LENGTH) / distance, 0.0, 1.0)
	_streak.visible = head > tail
	# The muzzle is at +0.5 and the target at -0.5.
	_streak.position.z = 0.5 - (tail + head) / 2.0
	_streak.scale = Vector3(WIDTH, WIDTH, maxf(head - tail, 0.001))
