class_name BattleEffects
extends Node3D
## Everything that flashes, burns and explodes in a match, driven by the events of the world. Cohors' CombatFx3D
## draws muzzle flashes, tracers and impacts; explosions and the lightning of the Rift are added here.

## CombatFx3D sizes its particles for a camera closer than ours.
const PARTICLE_SIZE := 2.2
const LIGHTNING_SECONDS := 4.0
const LIGHTNING_SCALE := 1.6
const ARCH_HEIGHT := 7.0
const WAVE_SECONDS := 1.4
## Times the radius of the Rift Site.
const WAVE_REACH := 2.2
## How long a splat stays on the ground.
const BLOOD_SECONDS := 10.0
const BLOOD_SCALE := 1.7

var _world: MatchWorld
var _combat := CombatFx3D.new()
var _blood: ShaderMaterial


func setup(world: MatchWorld) -> void:
	_world = world
	_combat.combat_channel = world.combat_events
	_combat.registry = world.registry
	_combat.vision = world.vision
	add_child(_combat)
	add_child(Debris.ground(world.map.size))
	_combat.core.position_of = _position_of
	_adapt_particles()
	_combat.bind_projectiles(world.combat.presenter)
	world.units.map(_watch)
	world.unit_spawned.connect(_watch)
	world.combat.structure_attacked.connect(func(unit: GameUnit, building: GameBuilding) -> void:
		if _has_tracer(unit):
			_combat.on_attack(unit.entity_id, building.entity_id, true))
	world.combat.presenter.effect.connect(_on_projectile)
	world.unit_died.connect(_on_unit_died)
	world.building_destroyed.connect(func(building: GameBuilding) -> void:
		var radius := building.data.footprint.x * 0.45
		_explode(building.global_position, radius, 0.0)
		_scatter(building.global_position + Vector3(0, 1, 0), radius * 1.6, building.data.faction))
	world.rift_site.captured.connect(_on_rift_captured)


func _watch(unit: GameUnit) -> void:
	if _has_tracer(unit):
		_combat.watch(unit.weapon)


# A blow has no tracer.
func _has_tracer(unit: GameUnit) -> bool:
	return unit.data.fire_policy != UnitData.FirePolicy.CONTACT


func _on_projectile(outcome: String, at: Vector3, event: Dictionary) -> void:
	var shooter := _world.registry.resolve(int(event.get("source", EntityId.INVALID))) as GameUnit
	if outcome == "hit" and shooter != null and shooter.data.blast_radius > 0.0:
		_explode(at, shooter.data.blast_radius * 0.5, 0.0)


func _on_unit_died(unit: GameUnit) -> void:
	if unit.data.radius >= 1.0:
		_explode(_position_of(unit), unit.data.radius * 1.1, NAN if unit.data.domain == &"air" else 0.0)
		if unit.data.domain != &"water":
			_scatter(_position_of(unit), unit.data.radius, unit.data.faction)
	else:
		_bleed(unit.global_position)


# Lightning strikes the arches and a wave in the colour of the new owner runs out. It is seen from everywhere, like
# the ring that changes its colour.
func _on_rift_captured(team: int) -> void:
	if not EffectPacks.is_drawing():
		return
	var center := _world.rift_site.global_position
	_send_wave(center, VisualRegistry.FACTION_COLORS[_world.factions[team]])
	var lightning := EffectPacks.instantiate(EffectPacks.LIGHTNING)
	if lightning == null:
		return
	# The scorch mark belongs on the ground.
	lightning.get_node("Scorch").free()
	lightning.position = center + Vector3(0, ARCH_HEIGHT, 0)
	lightning.scale = Vector3.ONE * LIGHTNING_SCALE
	add_child(lightning)
	get_tree().create_timer(LIGHTNING_SECONDS).timeout.connect(lightning.queue_free)


func _send_wave(center: Vector3, color: Color) -> void:
	var ring := TorusMesh.new()
	ring.inner_radius = 0.93
	ring.outer_radius = 1.0
	ring.rings = 64
	ring.ring_segments = 4
	var material := StandardMaterial3D.new()
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	material.albedo_color = color * 2.5
	ring.material = material
	var wave := MeshInstance3D.new()
	wave.mesh = ring
	wave.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	wave.position = center + Vector3(0, 0.25, 0)
	add_child(wave)
	var reach := _world.catalog.rules.rift_radius * WAVE_REACH
	var tween := wave.create_tween().set_parallel().set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_CUBIC)
	tween.tween_property(wave, "scale", Vector3(reach, 1, reach), WAVE_SECONDS).from(Vector3.ONE)
	tween.tween_property(material, "albedo_color", Color.BLACK, WAVE_SECONDS)
	tween.chain().tween_callback(wave.queue_free)


func _scatter(at: Vector3, radius: float, faction: StringName) -> void:
	if _is_seen(at):
		Debris.spawn(self, at, radius, faction)


# A small, dark splat (VFX-BLD-01).
func _bleed(at: Vector3) -> void:
	var splat := EffectPacks.instantiate(EffectPacks.BLOOD) if _is_seen(at) else null
	if splat == null:
		return
	var particles := splat.get_node("Splat") as GPUParticles3D
	if _blood == null:
		_blood = particles.process_material.duplicate()
		_blood.set_shader_parameter("start_lifetime", Vector4(0, BLOOD_SECONDS, BLOOD_SECONDS, 0))
	particles.process_material = _blood
	particles.lifetime = BLOOD_SECONDS
	splat.basis = Basis(Vector3.UP, randf() * TAU).scaled(Vector3.ONE * BLOOD_SCALE)
	splat.position = Vector3(at.x, 0.04, at.z)
	add_child(splat)
	get_tree().create_timer(BLOOD_SECONDS).timeout.connect(splat.queue_free)


func _is_seen(at: Vector3) -> bool:
	return _world.is_ground_visible_to(GameIds.PLAYER, Vector2(at.x, at.z))


func _explode(at: Vector3, radius: float, ground: float) -> void:
	if _is_seen(at):
		Explosion.spawn(self, at, radius, ground)


# CombatFx3D draws every particle one metre wide, because its material ignores the scale of the particles. See
# the framework capability map.
func _adapt_particles() -> void:
	for emitter: CPUParticles3D in _combat.find_children("*", "CPUParticles3D", true, false):
		var material := (emitter.mesh as QuadMesh).material as StandardMaterial3D
		material.billboard_keep_scale = true
		material.albedo_texture = load(Explosion.SMOKE)
		emitter.scale_amount_min *= PARTICLE_SIZE
		emitter.scale_amount_max *= PARTICLE_SIZE


# Effects appear at chest height of a unit and on the roof of a building, not at their feet.
func _position_of(entity: Node3D) -> Vector3:
	var height: float = entity.data.height * 0.6 if entity is GameUnit else float(entity.data.footprint.x) * 0.45
	return entity.global_position + Vector3(0, height, 0)
