class_name MatchSounds
extends Node
## Turns what happens in a match into sounds. It only listens: nothing in the match waits for a sound or knows of it.

const HARVEST_SECONDS := 1.1
const HARVEST_REACH := 4.0
## Units of at least this radius are machines or great beasts.
const VEHICLE_RADIUS := 1.0

var _world: MatchWorld
var _harvest_left := 0.0
var _hum := AudioStreamPlayer.new()


func setup(world: MatchWorld) -> void:
	_world = world
	world.units.map(_watch)
	world.unit_spawned.connect(func(unit: GameUnit) -> void:
		_watch(unit)
		if unit.team == GameIds.PLAYER:
			_play(&"produce_done_" + unit.data.faction, unit.global_position))
	world.combat_events.subscribe(_on_combat_event)
	world.combat.presenter.effect.connect(_on_projectile)
	world.unit_downed.connect(func(unit: GameUnit) -> void: _play(&"death_infantry", unit.global_position))
	world.unit_died.connect(func(unit: GameUnit) -> void:
		if unit.downed == null:
			_play(&"death_vehicle" if unit.data.radius >= VEHICLE_RADIUS else &"death_infantry", unit.global_position))
	world.building_destroyed.connect(func(building: GameBuilding) -> void:
		_play(&"collapse_" + building.data.faction, building.global_position))
	world.building_completed.connect(func(building: GameBuilding) -> void:
		if building.team == GameIds.PLAYER:
			_play(&"build_done_" + building.data.faction, building.global_position))
	world.abilities.used.connect(func(unit: GameUnit, ability: AbilityData, _target: GameUnit, point: Vector2) -> void:
		if ability.target == AbilityData.Target.POINT and ability.unit_damage > 0:
			_play(&"impact_siege", Vector3(point.x, 0, point.y))
		elif ability.target != AbilityData.Target.SELF:
			_play(_shot_of(unit), unit.global_position))
	# The ring is seen from everywhere, and so its change is heard from everywhere.
	world.rift_site.captured.connect(func(_team: int) -> void: Sound.play(&"rift_captured"))
	_start_hum()


func _process(delta: float) -> void:
	if _world == null:
		return
	if _hum.playing:
		var center := _world.map.rift_site
		_hum.volume_db = linear_to_db(maxf(Sound.loudness_at(Vector3(center.x, 0, center.y)), 0.0001))
	_harvest_left -= delta
	if _harvest_left <= 0.0:
		_harvest_left = HARVEST_SECONDS
		_play_harvest()


func _start_hum() -> void:
	add_child(_hum)
	var stream := Sound.stream_of(&"ambience_rift") as AudioStreamOggVorbis
	if stream != null:
		stream.loop = true
		_hum.stream = stream
		_hum.bus = &"Ambience"
		_hum.volume_db = -80.0
		_hum.play()


func _watch(unit: GameUnit) -> void:
	var weapon: AttackComponent = unit.weapon
	if weapon is ProjectileAttackComponent:
		weapon.projectile_launched.connect(func(_id: int) -> void: _play(_shot_of(unit), unit.global_position))
	elif weapon != null:
		weapon.attack_performed.connect(func(_target: Node, _applied: int) -> void: _play(_shot_of(unit), unit.global_position))
	if unit.data.is_healer():
		unit.healed.connect(func(_patient: GameUnit, _amount: int) -> void: _play(&"heal", unit.global_position))


static func _shot_of(unit: GameUnit) -> StringName:
	return &"weapon_%s_fire" % unit.data.id


# A shell with a blast is one explosion, however many it hits; a miss strikes the ground.
func _on_projectile(outcome: String, at: Vector3, event: Dictionary) -> void:
	var shooter := _world.registry.resolve(int(event.get("source", EntityId.INVALID))) as GameUnit
	if outcome != "hit":
		_play(&"impact_kinetic", at)
	elif shooter != null and shooter.data.blast_radius > 0.0:
		_play(_impact_of(shooter.data.damage_type), at)


func _on_combat_event(event: GameEvent) -> void:
	if event.name != GameEvents.DAMAGE_APPLIED or event.payload.get("kind") == DamageableComponent.DamageSource.AREA:
		return
	var type := StringName(event.payload.get("damage_type", &""))
	var target := _world.registry.resolve(event.subject) as BaseEntity
	var shooter := _world.registry.resolve(event.other) as GameUnit
	if target == null or type.is_empty() or (shooter != null and shooter.data.blast_radius > 0.0):
		return
	var multiplier: float = _world.catalog.damage_matrix.get_multiplier(type, target.data.armor_class)
	_play(_impact_of(Impacts.shape_of(type, multiplier)), target.global_position)


static func _impact_of(type: StringName) -> StringName:
	return &"impact_" + type.to_lower()


# One worker in view speaks for all who gather the same.
func _play_harvest() -> void:
	var heard := {}
	for worker in _world.units:
		if not worker.data.is_worker() or not _world.harvest.is_working(worker):
			continue
		var node: ResourceNode = _world.harvest.last_node_of(worker)
		if node == null or heard.has(node.type) or worker.global_position.distance_to(node.global_position) > HARVEST_REACH:
			continue
		heard[node.type] = true
		_play(&"harvest_" + node.type, worker.global_position)


# What the fog hides is not heard.
func _play(event: StringName, at: Vector3) -> void:
	if _world.is_ground_visible_to(GameIds.PLAYER, Vector2(at.x, at.z)):
		Sound.play_at(event, at)
