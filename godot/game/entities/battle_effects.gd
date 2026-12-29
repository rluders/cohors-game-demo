class_name BattleEffects
extends Node3D
## Everything that flashes, burns and explodes in a match, driven by the events of the world. Cohors' CombatFx3D
## draws muzzle flashes, tracers and smoke; impacts, explosions and the lightning of the Rift are added here.

## CombatFx3D is made for a camera closer than ours.
const EFFECT_SCALE := 1.5
const LIGHTNING_SECONDS := 4.0
const LIGHTNING_SCALE := 1.6
const ARCH_HEIGHT := 7.0
const WAVE_SECONDS := 1.4
## Times the radius of the Rift Site.
const WAVE_REACH := 2.2
## How long a splat stays on the ground.
const BLOOD_SECONDS := 10.0
const BLOOD_SCALE := 1.7
const SLAM_COLOR := Color("ff8a3c")
const SLAM_SECONDS := 0.6
const VOLLEY_SHOTS := 12
const BURST_ROUNDS := 3
const BURST_INTERVAL := 0.07
## Who suppresses at least this much with a shot carries an automatic rifle, in percent.
const BURST_SUPPRESSION := 5.0
const VOLLEY_INTERVAL := 0.05

var _world: MatchWorld
var _combat := CombatFx3D.new()
var _impacts := Impacts.new()
var _blood: ShaderMaterial


func setup(world: MatchWorld) -> void:
	_world = world
	_combat.combat_channel = world.combat_events
	_combat.registry = world.registry
	_combat.vision = world.vision
	_combat.effect_scale = EFFECT_SCALE
	_combat.impact_scene = _nothing()
	_combat.tracer_scene = BulletStreak.scene()
	_combat.durations[CombatFxCore.Kind.TRACER] = BulletStreak.LONGEST
	add_child(_combat)
	add_child(_impacts)
	world.combat_events.subscribe(_on_combat_event)
	add_child(Debris.ground(world.map.size))
	_combat.core.position_of = _position_of
	_combat.bind_projectiles(world.combat.presenter)
	world.units.map(_watch)
	world.unit_spawned.connect(_watch)
	world.combat.presenter.effect.connect(_on_projectile)
	world.unit_died.connect(_on_unit_died)
	world.unit_downed.connect(func(unit: GameUnit) -> void: _bleed(unit.global_position))
	world.building_destroyed.connect(func(building: GameBuilding) -> void:
		var radius := building.data.footprint.x * 0.45
		_explode(building.global_position, radius, 0.0)
		_scatter(building.global_position + Vector3(0, 1, 0), radius * 1.6, building.data.faction))
	world.rift_site.captured.connect(_on_rift_captured)
	world.abilities.used.connect(_on_ability)


func _watch(unit: GameUnit) -> void:
	if _has_tracer(unit):
		_combat.watch(unit.weapon)
		if _is_automatic(unit.data):
			unit.weapon.attack_performed.connect(func(target: Node, _applied: int) -> void: _finish_burst(unit, target))


# Riflemen fire bursts. The first round is the one of CombatFx3D.
func _is_automatic(data: UnitData) -> bool:
	return data.is_on_foot() and data.damage_type == &"Kinetic" and data.fire_policy == UnitData.FirePolicy.DIRECT and data.suppression >= BURST_SUPPRESSION


func _finish_burst(unit: GameUnit, target: Node) -> void:
	if not target is Node3D or not EffectPacks.is_drawing():
		return
	var at := _position_of(target)
	for i in range(1, BURST_ROUNDS):
		get_tree().create_timer(i * BURST_INTERVAL).timeout.connect(func() -> void:
			if is_instance_valid(unit) and unit.is_alive() and _is_seen(unit.global_position):
				_shoot(unit, at + Vector3(randf_range(-0.3, 0.3), randf_range(-0.2, 0.3), randf_range(-0.3, 0.3))))


# A blow has no tracer.
func _has_tracer(unit: GameUnit) -> bool:
	return unit.data.fire_policy != UnitData.FirePolicy.CONTACT


func _on_projectile(outcome: String, at: Vector3, event: Dictionary) -> void:
	var shooter := _world.registry.resolve(int(event.get("source", EntityId.INVALID))) as GameUnit
	if outcome != "hit":
		_hit(&"Siege", at, Vector3.DOWN, 0.5)
	elif shooter != null and shooter.data.blast_radius > 0.0:
		_explode(at, shooter.data.blast_radius * 0.5, 0.0, true)


func _on_combat_event(event: GameEvent) -> void:
	if event.name != GameEvents.DAMAGE_APPLIED or not EffectPacks.is_drawing():
		return
	# A blast has its explosion already.
	if event.payload.get("kind") == DamageableComponent.DamageSource.AREA:
		return
	var type := StringName(event.payload.get("damage_type", &""))
	var target := _world.registry.resolve(event.subject) as BaseEntity
	if target == null or not Impacts.SHAPES.has(type):
		return
	var shooter := _world.registry.resolve(event.other) as Node3D
	var from := _position_of(shooter) if shooter != null else target.global_position + Vector3(0, 5, 0)
	var at := _surface_of(target, from)
	var multiplier: float = _world.catalog.damage_matrix.get_multiplier(type, target.data.armor_class)
	_hit(Impacts.shape_of(type, multiplier), at, at - from, clampf(target.data.radius, 0.8, 1.5) if target is GameUnit else 1.5)


# Where a hit from `from` meets the entity: the side of a unit, the nearest wall of a building.
func _surface_of(target: BaseEntity, from: Vector3) -> Vector3:
	if target is GameBuilding:
		var wall := NavigationService.edge_point(target.footprint(), Vector2(from.x, from.z))
		return Vector3(wall.x, maxf(1.2, from.y), wall.y)
	var center := _position_of(target)
	return center + (from - center).normalized() * (target as GameUnit).data.radius * 0.8


func _hit(type: StringName, at: Vector3, direction: Vector3, size: float) -> void:
	if EffectPacks.is_drawing() and _is_seen(at):
		_impacts.play(type, at, direction, size)


# Cohors has one impact for all hits; an empty scene in its place leaves ours alone.
static func _nothing() -> PackedScene:
	var root := Node3D.new()
	var scene := PackedScene.new()
	scene.pack(root)
	root.free()
	return scene


func _on_unit_died(unit: GameUnit) -> void:
	if unit.data.radius >= 1.0:
		_explode(_position_of(unit), unit.data.radius * 1.1, NAN if unit.data.domain == &"air" else 0.0)
		if unit.data.domain != &"water":
			_scatter(_position_of(unit), unit.data.radius, unit.data.faction)
	elif unit.downed == null:
		_bleed(unit.global_position)


# VFX-ABL-01: a slam bursts and sends a wave to the edge of its area, a volley rakes it, a bolt flies to its target.
func _on_ability(unit: GameUnit, ability: AbilityData, target: GameUnit, point: Vector2) -> void:
	var at := Vector3(point.x, 0.4, point.y)
	if not EffectPacks.is_drawing() or ability.target == AbilityData.Target.SELF or not (_is_seen(at) or unit.team == GameIds.PLAYER):
		return
	if ability.target == AbilityData.Target.POINT and ability.unit_damage > 0:
		_explode(at, ability.radius * 0.6, 0.0, true)
		_send_wave(at, SLAM_COLOR, ability.radius, SLAM_SECONDS)
	elif ability.target == AbilityData.Target.POINT:
		for i in VOLLEY_SHOTS:
			get_tree().create_timer(i * VOLLEY_INTERVAL).timeout.connect(func() -> void:
				if is_instance_valid(unit):
					_shoot(unit, at + Vector3(1, 0, 0).rotated(Vector3.UP, randf() * TAU) * ability.radius * sqrt(randf())))
	else:
		_shoot(unit, _position_of(target) if target != null else at)


func _shoot(unit: GameUnit, at: Vector3) -> void:
	_combat.core.play(CombatFxCore.Kind.TRACER, unit.team, _position_of(unit), at)
	_hit(unit.data.damage_type, at, at - _position_of(unit), 1.0)


# Lightning strikes the arches and a wave in the colour of the new owner runs out. It is seen from everywhere, like
# the ring that changes its colour.
func _on_rift_captured(team: int) -> void:
	if not EffectPacks.is_drawing():
		return
	var center := _world.rift_site.global_position
	_send_wave(center, VisualRegistry.FACTION_COLORS[_world.factions[team]], _world.catalog.rules.rift_radius * WAVE_REACH, WAVE_SECONDS)
	var lightning := EffectPacks.instantiate(EffectPacks.LIGHTNING)
	if lightning == null:
		return
	# The scorch mark belongs on the ground.
	lightning.get_node("Scorch").free()
	lightning.position = center + Vector3(0, ARCH_HEIGHT, 0)
	lightning.scale = Vector3.ONE * LIGHTNING_SCALE
	add_child(lightning)
	get_tree().create_timer(LIGHTNING_SECONDS).timeout.connect(lightning.queue_free)


func _send_wave(center: Vector3, color: Color, reach: float, seconds: float) -> void:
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
	var tween := wave.create_tween().set_parallel().set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_CUBIC)
	tween.tween_property(wave, "scale", Vector3(reach, 1, reach), seconds).from(Vector3.ONE)
	tween.tween_property(material, "albedo_color", Color.BLACK, seconds)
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


func _explode(at: Vector3, radius: float, ground: float, is_shell := false) -> void:
	if _is_seen(at):
		Explosion.spawn(self, at, radius, ground, is_shell)


# Effects appear at chest height of a unit and on the roof of a building, not at their feet.
func _position_of(entity: Node3D) -> Vector3:
	var height: float = entity.data.height * 0.6 if entity is GameUnit else float(entity.data.footprint.x) * 0.45
	return entity.global_position + Vector3(0, height, 0)
