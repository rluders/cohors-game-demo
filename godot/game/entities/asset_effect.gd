class_name AssetEffect
## Smoke, steam, flames and sparks that belong to a model (VFX-AST-01). They run on the graphics card and stop outside the
## picture. No pack is needed.

const SMOKE_PICTURE := "res://assets/vfx/smoke.png"
## The picture is soft: an opacity of 1 still looks thin.
## amount, seconds, rise in sizes per second, spread in degrees, size at the start and end, colours, whether it glows
const KINDS := {
	&"smoke": [24, 4.2, 0.75, 9.0, 0.45, 1.7, [Color(0.09, 0.08, 0.075, 0.0), Color(0.16, 0.145, 0.135, 1.0), Color(0.3, 0.28, 0.27, 0.0)], false],
	&"steam": [12, 3.0, 0.8, 8.0, 0.35, 1.4, [Color(0.75, 0.78, 0.8, 0.0), Color(0.75, 0.78, 0.8, 0.75), Color(0.8, 0.82, 0.85, 0.0)], false],
	&"fire": [18, 0.75, 1.5, 7.0, 1.1, 0.35, [Color(1.5, 0.75, 0.2, 0.0), Color(1.7, 0.6, 0.09, 1.0), Color(0.7, 0.09, 0.0, 0.0)], true],
	&"embers": [10, 1.9, 1.3, 24.0, 0.07, 0.03, [Color(3.0, 1.4, 0.35, 1.0), Color(2.6, 0.8, 0.12, 1.0), Color(0.8, 0.1, 0.0, 0.0)], true],
	&"care": [14, 1.1, 0.9, 12.0, 0.16, 0.05, [Color(0.4, 2.2, 0.9, 0.0), Color(0.5, 2.6, 1.1, 1.0), Color(0.2, 1.6, 0.7, 0.0)], true],
	&"exhaust": [10, 0.9, 0.9, 12.0, 0.3, 0.9, [Color(0.2, 0.2, 0.2, 0.0), Color(0.22, 0.21, 0.2, 0.8), Color(0.3, 0.3, 0.3, 0.0)], false],
}

static var _meshes := {}
static var _processes := {}


## Null without a window. `size` is the width of the opening it comes from, in metres.
static func create(kind: StringName, size: float) -> GPUParticles3D:
	if not EffectPacks.is_drawing():
		return null
	var set_up: Array = KINDS[kind]
	var particles := GPUParticles3D.new()
	particles.name = String(kind).capitalize()
	particles.amount = set_up[0]
	particles.lifetime = set_up[1]
	particles.preprocess = set_up[1]
	particles.process_material = _process(kind, size)
	particles.draw_pass_1 = _mesh(set_up[7])
	particles.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var reach: float = size * (2.0 + set_up[1] * set_up[2])
	particles.visibility_aabb = AABB(Vector3(-reach / 2, -size, -reach / 2), Vector3(reach, reach + size, reach))
	return particles


static func _process(kind: StringName, size: float) -> ParticleProcessMaterial:
	var key := [kind, size]
	if not _processes.has(key):
		var set_up: Array = KINDS[kind]
		var made := ParticleProcessMaterial.new()
		made.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_SPHERE
		made.emission_sphere_radius = size * 0.28
		made.direction = Vector3.UP
		made.spread = set_up[3]
		made.initial_velocity_min = size * set_up[2] * 0.75
		made.initial_velocity_max = size * set_up[2] * 1.25
		made.gravity = Vector3(size * 0.09, 0, size * 0.05) if not set_up[7] else Vector3.ZERO  # the wind of the map
		made.angle_min = -180.0
		made.angle_max = 180.0
		made.angular_velocity_min = -30.0
		made.angular_velocity_max = 30.0
		made.scale_min = size * 0.8
		made.scale_max = size * 1.2
		var growth := Curve.new()
		growth.max_value = 2.0
		growth.add_point(Vector2(0, set_up[4]))
		growth.add_point(Vector2(1, set_up[5]))
		made.scale_curve = CurveTexture.new()
		made.scale_curve.curve = growth
		var ramp := Gradient.new()
		ramp.offsets = PackedFloat32Array([0.0, 0.1, 1.0])
		ramp.colors = PackedColorArray(set_up[6])
		made.color_ramp = GradientTexture1D.new()
		made.color_ramp.gradient = ramp
		made.color_ramp.use_hdr = true
		_processes[key] = made
	return _processes[key]


static func _mesh(is_glowing: bool) -> QuadMesh:
	if not _meshes.has(is_glowing):
		var material := StandardMaterial3D.new()
		material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		material.blend_mode = BaseMaterial3D.BLEND_MODE_ADD if is_glowing else BaseMaterial3D.BLEND_MODE_MIX
		material.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
		material.billboard_keep_scale = true
		material.vertex_color_use_as_albedo = true
		material.albedo_texture = load(SMOKE_PICTURE)
		_meshes[is_glowing] = QuadMesh.new()
		_meshes[is_glowing].material = material
	return _meshes[is_glowing]
