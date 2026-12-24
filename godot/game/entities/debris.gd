class_name Debris
extends GPUParticles3D
## Chunks thrown out by a destroyed vehicle or building (VFX-DEB-01). They land, lie there and shrink away.
## Presentation only: they block nothing. It frees itself.

const SECONDS := 5.0
## Chunks per metre of radius.
const DENSITY := 9.0
const MAX_CHUNKS := 48
const COLORS: Dictionary[StringName, Array] = {
	&"dominion": [Color("d8d9d4"), Color("5c636b"), Color("33373c")],
	&"clans": [Color("6b4a32"), Color("4a4543"), Color("2c2622")],
}

static var _materials: Dictionary[StringName, ParticleProcessMaterial] = {}
static var _mesh: Mesh


## `radius` is the size of what broke, in metres.
static func spawn(parent: Node, at: Vector3, radius: float, faction: StringName) -> void:
	if not EffectPacks.is_drawing():
		return
	var debris := Debris.new()
	debris.amount = clampi(roundi(radius * DENSITY), 8, MAX_CHUNKS)
	debris.lifetime = SECONDS
	debris.one_shot = true
	debris.explosiveness = 1.0
	debris.process_material = _process_material(faction)
	debris.draw_pass_1 = _chunk()
	# Chunks fly at most this far, and are not culled while the wreck itself is out of view.
	debris.visibility_aabb = AABB(Vector3(-16, -6, -16), Vector3(32, 20, 32))
	debris.position = at
	debris.finished.connect(debris.queue_free)
	parent.add_child(debris)
	debris.emitting = true


## The ground that chunks land on. One for the whole map.
static func ground(size: Vector2) -> GPUParticlesCollisionBox3D:
	var box := GPUParticlesCollisionBox3D.new()
	box.size = Vector3(size.x, 2.0, size.y)
	box.position = Vector3(size.x / 2.0, -1.0, size.y / 2.0)
	return box


static func _process_material(faction: StringName) -> ParticleProcessMaterial:
	if not _materials.has(faction):
		var material := ParticleProcessMaterial.new()
		material.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_SPHERE
		material.emission_sphere_radius = 0.8
		material.direction = Vector3.UP
		material.spread = 62.0
		material.initial_velocity_min = 5.0
		material.initial_velocity_max = 13.0
		material.gravity = Vector3(0, -19.0, 0)
		material.particle_flag_rotate_y = false
		material.angle_min = -180.0
		material.angle_max = 180.0
		material.scale_min = 0.35
		material.scale_max = 1.3
		var shrink := Curve.new()
		shrink.add_point(Vector2(0, 1))
		shrink.add_point(Vector2(0.75, 1))
		shrink.add_point(Vector2(1, 0))
		var shrink_texture := CurveTexture.new()
		shrink_texture.curve = shrink
		material.scale_curve = shrink_texture
		var gradient := Gradient.new()
		gradient.interpolation_mode = Gradient.GRADIENT_INTERPOLATE_CONSTANT
		gradient.offsets = PackedFloat32Array([0.0, 0.35, 0.7])
		gradient.colors = PackedColorArray(COLORS[faction])
		var colors := GradientTexture1D.new()
		colors.gradient = gradient
		material.color_initial_ramp = colors
		material.collision_mode = ParticleProcessMaterial.COLLISION_RIGID
		material.collision_friction = 0.55
		material.collision_bounce = 0.28
		_materials[faction] = material
	return _materials[faction]


# An uneven plate, so that chunks do not read as dice.
static func _chunk() -> Mesh:
	if _mesh == null:
		var mesh := PrismMesh.new()
		mesh.size = Vector3(0.75, 0.5, 0.34)
		mesh.left_to_right = 0.2
		var material := StandardMaterial3D.new()
		material.vertex_color_use_as_albedo = true
		material.vertex_color_is_srgb = true
		material.roughness = 0.75
		material.metallic = 0.2
		mesh.material = material
		_mesh = mesh
	return _mesh
