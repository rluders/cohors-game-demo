class_name Impacts
extends MultiMeshInstance3D
## What a hit looks like (VFX-IMP-01): one shape for each damage type, and one for a hit that the armor throws back.
## All of them are one draw call. The oldest is replaced when there are more than CAPACITY at once.

const CAPACITY := 128
const SHADER := preload("res://game/entities/impact.gdshader")
const DEFLECTED := &"Deflected"
## Damage type -> [index of the shape in the shader, seconds, size in metres].
const SHAPES := {
	&"Kinetic": [0, 0.25, 0.7], &"Piercing": [1, 0.3, 1.2], &"Explosive": [2, 0.5, 1.1], &"Siege": [3, 0.8, 1.6],
	&"Melee": [4, 0.3, 1.1], &"Aether": [5, 0.45, 1.2], DEFLECTED: [6, 0.3, 0.8],
}
## A hit below this share of its damage counts as deflected (GDD: Combat Model).
const DEFLECTION := 0.6

var _next := 0
var _now := 0.0


func _init() -> void:
	var quad := QuadMesh.new()
	quad.size = Vector2.ONE * 2.0
	quad.material = ShaderMaterial.new()
	(quad.material as ShaderMaterial).shader = SHADER
	multimesh = MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_3D
	multimesh.use_custom_data = true
	multimesh.mesh = quad
	multimesh.instance_count = CAPACITY
	for i in CAPACITY:
		multimesh.set_instance_custom_data(i, Color(0, -100, 0, 0))
	cast_shadow = SHADOW_CASTING_SETTING_OFF
	# Instances are moved all over the map; the bounds would have to be computed again for each.
	custom_aabb = AABB(Vector3(-1000, -100, -1000), Vector3(3000, 200, 3000))


func _process(delta: float) -> void:
	_now += delta
	(multimesh.mesh.surface_get_material(0) as ShaderMaterial).set_shader_parameter("now", _now)


## Plays the impact of `type` at `at`, for a hit that was going in `direction`.
func play(type: StringName, at: Vector3, direction: Vector3, size := 1.0) -> void:
	var shape: Array = SHAPES[type]
	var way := direction.normalized() if direction.length_squared() > 0.0001 else Vector3.RIGHT
	var side := Vector3.UP.cross(way) if absf(way.y) < 0.99 else Vector3.RIGHT
	var turned := Basis(side.normalized(), way.cross(side).normalized(), way).scaled(Vector3.ONE * shape[2] * size)
	multimesh.set_instance_transform(_next, Transform3D(turned, at))
	multimesh.set_instance_custom_data(_next, Color(shape[0], _now, randf(), shape[1]))
	_next = (_next + 1) % CAPACITY


## The shape for a hit of `type` that armor multiplies by `multiplier`.
static func shape_of(type: StringName, multiplier: float) -> StringName:
	return DEFLECTED if multiplier < DEFLECTION else type
