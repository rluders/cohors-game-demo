class_name Explosion
extends Node3D
## A burst of fire and smoke (VFX-EXP-01), for blasts and for destroyed vehicles and buildings. It frees itself.
## With the Pyrolux pack it is that explosion, otherwise a simpler one drawn here.
## Small hits, flashes and tracers are Cohors' CombatFx3D.

const SMOKE := "res://assets/vfx/smoke.png"
const FIRE_SECONDS := 0.7
const SMOKE_SECONDS := 2.2
const LIGHT_SECONDS := 0.25
## The smoke of a shell, which must not hide the fight around it.
const SHELL_SMOKE_SECONDS := 1.0
const SHELL_SMOKE_OPACITY := 0.3
const SCORCH_SECONDS := 12.0
## PyroluxExplosion3D.Style.
const STYLE_GROUND := 0
const STYLE_AIR := 1

static var _materials := {}


## `radius` is the reach of the fire in metres. `ground` is the height of the ground below, or NAN in the air.
## `is_shell` leaves less smoke than something that is destroyed.
static func spawn(parent: Node, at: Vector3, radius: float, ground := NAN, is_shell := false) -> void:
	if not EffectPacks.is_drawing():
		return
	var pack := EffectPacks.instantiate(EffectPacks.EXPLOSION)
	if pack != null:
		_spawn_pack(pack, parent, at, radius, ground, is_shell)
		return
	var explosion := Explosion.new()
	explosion.position = at
	explosion.add_child(_cloud(radius * 1.7, 14, SHELL_SMOKE_SECONDS if is_shell else SMOKE_SECONDS, Vector3(0, 0.9, 0), false,
		[Color(0.13, 0.11, 0.1, 0.0), Color(0.12, 0.105, 0.1, SHELL_SMOKE_OPACITY if is_shell else 0.75), Color(0.3, 0.28, 0.26, 0.0)]))
	explosion.add_child(_cloud(radius * 1.6, 16, FIRE_SECONDS, Vector3.ZERO, true,
		[Color(3.2, 1.9, 0.8, 1.0), Color(2.6, 0.8, 0.12, 0.9), Color(0.8, 0.12, 0.0, 0.0)]))
	var light := OmniLight3D.new()
	light.light_color = Color("ff9a4a")
	light.light_energy = 5.0
	light.omni_range = radius * 4.0
	light.position.y = radius * 0.6
	explosion.add_child(light)
	parent.add_child(explosion)
	var tween := explosion.create_tween()
	tween.tween_property(light, "light_energy", 0.0, LIGHT_SECONDS)
	tween.tween_interval(SMOKE_SECONDS)
	tween.tween_callback(explosion.queue_free)


# The Pyrolux explosion, by property names because the script may not be installed.
static func _spawn_pack(pack: Node3D, parent: Node, at: Vector3, radius: float, ground: float, is_shell: bool) -> void:
	var is_grounded := not is_nan(ground)
	pack.set("style", STYLE_GROUND if is_grounded else STYLE_AIR)
	pack.set("radius", radius)
	pack.set("scorch_time", SCORCH_SECONDS)
	if is_shell:
		pack.set("smoke_time", SHELL_SMOKE_SECONDS)
		pack.set("smoke_opacity", SHELL_SMOKE_OPACITY)
		pack.set("burn_time", 0.0)
	pack.position = Vector3(at.x, ground, at.z) if is_grounded else at
	pack.connect("finished", pack.queue_free)
	parent.add_child(pack)


## Dark smoke that keeps rising, about `size` metres wide, for a burning building without the fire pack.
static func smoke_column(size: float) -> Node3D:
	var cloud := _cloud(size, 26, SMOKE_SECONDS, Vector3(0, 1.0, 0), false,
		[Color(0.1, 0.085, 0.08, 1.0), Color(0.12, 0.105, 0.1, 0.9), Color(0.3, 0.28, 0.26, 0.0)])
	cloud.one_shot = false
	cloud.explosiveness = 0.0
	cloud.spread = 15.0
	cloud.initial_velocity_min = size
	cloud.initial_velocity_max = size * 1.6
	cloud.damping_min = 0.0
	cloud.damping_max = 0.0
	return cloud


static func _cloud(size: float, amount: int, seconds: float, rise: Vector3, is_fire: bool, colors: Array) -> CPUParticles3D:
	var cloud := CPUParticles3D.new()
	var quad := QuadMesh.new()
	quad.material = _material(is_fire)
	cloud.mesh = quad
	cloud.amount = amount
	cloud.lifetime = seconds
	cloud.one_shot = true
	cloud.explosiveness = 0.92
	cloud.direction = Vector3.UP
	cloud.spread = 85.0
	cloud.initial_velocity_min = size * 0.4 / seconds
	cloud.initial_velocity_max = size * 1.3 / seconds
	cloud.damping_min = size * 0.3
	cloud.damping_max = size * 0.6
	cloud.gravity = rise
	cloud.angle_min = -180.0
	cloud.angle_max = 180.0
	cloud.angular_velocity_min = -35.0
	cloud.angular_velocity_max = 35.0
	cloud.scale_amount_min = size * 0.9
	cloud.scale_amount_max = size * 1.7
	var growth := Curve.new()
	growth.add_point(Vector2(0, 0.5))
	growth.add_point(Vector2(0.3, 0.85))
	growth.add_point(Vector2(1, 1))
	cloud.scale_amount_curve = growth
	var ramp := Gradient.new()
	ramp.offsets = PackedFloat32Array([0.0, 0.35, 1.0])
	ramp.colors = PackedColorArray(colors)
	cloud.color_ramp = ramp
	cloud.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	cloud.emitting = true
	return cloud


static func _material(is_fire: bool) -> StandardMaterial3D:
	if not _materials.has(is_fire):
		var material := StandardMaterial3D.new()
		material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		material.blend_mode = BaseMaterial3D.BLEND_MODE_ADD if is_fire else BaseMaterial3D.BLEND_MODE_MIX
		material.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
		# Without this, particles are drawn at the size of the mesh, whatever their own scale is.
		material.billboard_keep_scale = true
		material.vertex_color_use_as_albedo = true
		material.albedo_texture = load(SMOKE)
		_materials[is_fire] = material
	return _materials[is_fire]
