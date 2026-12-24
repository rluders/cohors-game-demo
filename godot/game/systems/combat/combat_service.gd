class_name CombatService
extends Node3D
## Wires Cohors combat to the match: weapons, target acquisition, projectiles and blasts. The game adds what
## Cohors does not have: attacks measured to the edge of a building footprint.

enum Attack { FIRED, WAITING, TOO_FAR, BLOCKED, IMPOSSIBLE }

const SECONDS_PER_TICK := 1.0 / GameIds.TICKS_PER_SECOND
## Smaller than any tick: what adding up seconds may be off by.
const ROUNDING := 0.0001

## A unit fired at a building. Cohors reports every other attack through the unit's AttackComponent.
signal structure_attacked(unit: GameUnit, building: GameBuilding)

var feed := TargetAcquisitionFeed.new()

## Draws the projectiles; effects listen to it.
var presenter: ProjectilePresenter

var _world: MatchWorld
var _projectiles := ProjectileSimulationBridge.new()
var _areas := AreaDamageBridge.new()
var _tick := 0
# Unit id -> seconds until it may shoot at a structure again.
var _structure_wait := {}


func setup(world: MatchWorld) -> void:
	_world = world
	feed.set_vision(world.vision.get_vision_grid())
	_projectiles.set_damage_sink(_on_projectile_hit)
	_areas.set_damage_sink(_on_blast_hit)
	_projectiles.set_area_damage(_areas)
	presenter = ProjectilePresenter.new(_projectiles, ProjectileAdapter3D.factory(), self)


func _exit_tree() -> void:
	if presenter != null:
		presenter.release()


func _process(_delta: float) -> void:
	if presenter != null:
		presenter.sync(Engine.get_physics_interpolation_fraction())


func create_weapon(data: UnitData) -> AttackComponent:
	var weapon: AttackComponent
	if data.delivery == UnitData.Delivery.INSTANT:
		weapon = AttackComponent.new()
	else:
		var ranged := ProjectileAttackComponent.new()
		ranged.projectile = _projectile_of(data)
		ranged.projectile_simulation = _projectiles
		weapon = ranged
	weapon.attack_range = data.attack_range
	weapon.damage = data.damage
	weapon.damage_type = data.damage_type
	weapon.cooldown = data.cooldown
	weapon.target_layers = data.target_layers
	weapon.requires_line_of_fire = data.fire_policy == UnitData.FirePolicy.DIRECT
	weapon.line_of_fire_geometry = _world.navigation.line_of_fire
	weapon.acquisition_radius = data.acquisition_radius
	weapon.leash = data.leash
	weapon.defensive_leash = data.leash
	weapon.stance = UnitStances.Stance.PASSIVE
	weapon.acquisition = feed
	return weapon


func forget(unit: GameUnit) -> void:
	_structure_wait.erase(unit.entity_id)


## Once per simulation tick, after movement.
func tick(units: Array[GameUnit], buildings: Array[GameBuilding]) -> void:
	_tick += 1
	for unit in units:
		# Effects change how fast a weapon recovers, not its values: setting those would restart the cooldown.
		var elapsed := SECONDS_PER_TICK * _world.abilities.attack_rate(unit)
		unit.weapon.tick(elapsed)
		if _structure_wait.has(unit.entity_id):
			_structure_wait[unit.entity_id] -= elapsed
	feed.step(units, _tick)
	_publish_targets(units, buildings)
	_projectiles.step(SECONDS_PER_TICK)
	presenter.flush_effects()


## Attacks `target` now if the rules allow it, and says what stands in the way otherwise.
func try_attack(unit: GameUnit, target: Node3D) -> Attack:
	if target is GameBuilding:
		return _attack_structure(unit, target)
	var weapon := unit.weapon
	match weapon.check_target(target):
		"":
			if weapon is ProjectileAttackComponent:
				var handle := AttackTarget.new()
				handle.target = target
				weapon.launch(_projectiles, target.entity_id, handle)
			else:
				weapon.try_attack(target)
			return Attack.FIRED
		"on_cooldown":
			return Attack.WAITING
		"out_of_range":
			return Attack.TOO_FAR
		"line_of_fire_blocked":
			return Attack.BLOCKED
	return Attack.IMPOSSIBLE


## The nearest enemy structure the unit sees and may hit within `reach` of its edge, or null.
func nearest_structure(unit: GameUnit, reach: float) -> GameBuilding:
	if not TargetLayers.accepts(unit.data.target_layers, TargetLayers.STRUCTURE):
		return null
	var best: GameBuilding
	var best_distance := reach
	for building in _world.buildings:
		if building.team == unit.team or not building.is_alive():
			continue
		var distance := NavigationService.distance_to(building.footprint(), unit.ground())
		if distance <= best_distance and _world.is_visible_to(unit.team, building):
			best = building
			best_distance = distance
	return best


func _attack_structure(unit: GameUnit, building: GameBuilding) -> Attack:
	var data := unit.data
	if not TargetLayers.accepts(data.target_layers, TargetLayers.STRUCTURE) or not building.is_alive():
		return Attack.IMPOSSIBLE
	var edge := NavigationService.edge_point(building.footprint(), unit.ground())
	if unit.ground().distance_to(edge) > data.attack_range:
		return Attack.TOO_FAR
	if data.fire_policy == UnitData.FirePolicy.DIRECT \
			and not _world.navigation.has_line_of_fire(unit.global_position, Vector3(edge.x, 0, edge.y)):
		return Attack.BLOCKED
	if _structure_wait.get(unit.entity_id, 0.0) > ROUNDING or unit.weapon.get_cooldown_remaining() > 0.0:
		return Attack.WAITING
	_structure_wait[unit.entity_id] = data.cooldown
	if unit.weapon is ProjectileAttackComponent:
		unit.weapon.launch(_projectiles, building.entity_id)
	else:
		building.health.apply_damage(data.damage, unit.entity_id, data.damage_type)
		structure_attacked.emit(unit, building)
	return Attack.FIRED


func _publish_targets(units: Array[GameUnit], buildings: Array[GameBuilding]) -> void:
	var ids := PackedInt64Array()
	var positions := PackedVector3Array()
	var ground := PackedVector2Array()
	var teams := PackedInt32Array()
	var layers := PackedInt32Array()
	var heights := PackedFloat32Array()
	var entities: Array = []
	entities.append_array(units)
	entities.append_array(buildings)
	for entity: BaseEntity in entities:
		if not entity.is_alive():
			continue
		var at := entity.global_position
		ids.append(entity.entity_id)
		positions.append(at)
		ground.append(Vector2(at.x, at.z))
		teams.append(entity.team)
		layers.append(entity.get_target_layer())
		heights.append(at.y)
	_projectiles.set_targets(ids, positions, layers)
	_areas.set_targets(ids, ground, teams, layers, heights)


func _on_projectile_hit(target: int, amount: int, source: int, damage_type: StringName) -> int:
	return _apply(target, amount, source, damage_type, DamageableComponent.DamageSource.PROJECTILE)


func _on_blast_hit(target: int, amount: int, source: int, damage_type: StringName) -> int:
	return _apply(target, amount, source, damage_type, DamageableComponent.DamageSource.AREA)


func _apply(target: int, amount: int, source: int, damage_type: StringName, kind: DamageableComponent.DamageSource) -> int:
	var entity := _world.registry.resolve(target) as BaseEntity
	if entity == null:
		return 0
	var applied: int = entity.health.apply_damage(amount, source, damage_type, kind)
	if applied > 0 and entity is GameUnit:
		feed.notify_attacked(target, source)
	return applied


func _projectile_of(data: UnitData) -> ProjectileData:
	var projectile := ProjectileData.new()
	projectile.motion = ProjectileData.Motion.ARCING if data.delivery == UnitData.Delivery.ARCING else ProjectileData.Motion.TRAVELLING
	projectile.speed = data.projectile_speed
	projectile.hit_radius = 0.6
	projectile.lifetime = 2.0 + 2.0 * data.attack_range / data.projectile_speed
	projectile.damage = data.damage
	projectile.damage_type = data.damage_type
	projectile.arc_height = data.attack_range * 0.4 if data.delivery == UnitData.Delivery.ARCING else 0.0
	projectile.blast_radius = data.blast_radius
	projectile.blast_falloff = ProjectileData.BlastFalloff.LINEAR
	projectile.blast_target_layers = data.target_layers
	return projectile

