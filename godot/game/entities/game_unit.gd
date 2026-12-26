class_name GameUnit
extends UnitEntity
## A unit of the game: a Cohors UnitEntity configured from UnitData. Cohors moves it and resolves its attacks;
## the UnitBrain decides what it does next.

signal died(unit: GameUnit)
## It is down, and dies unless a comrade helps in time.
signal went_down(unit: GameUnit)
signal rescued(unit: GameUnit)

const TURN_SPEED := 10.0
const STEP_HEIGHT := 0.11
const STEPS_PER_METRE := 2.6

@export var data: UnitData

var health: DamageableComponent
## Null for everything that is destroyed at once.
var downed: DownedComponent
var weapon: AttackComponent
var brain: UnitBrain
## Read by VisionManager: what an enemy remembers about this unit (MemoryService.kind_of).
var memory_kind: int

var _visual: Node3D
var _effect: EffectMarker
var _last_ground := Vector2.ZERO
var _stride := 0.0

# Units with the same profile are stepped as one batch, so profiles are shared per unit type.
static var _movement_profiles := {}
static var _navigation_profiles := {}


## Call before adding the unit to the tree.
func setup(owner_team: int, at: Vector2, world: MatchWorld) -> void:
	team = owner_team
	position = Vector3(at.x, data.altitude, at.y)
	sight_range = data.sight
	memory_kind = world.memory.kind_of(data)
	movement_profile = _movement_profile_of(data)
	navigation_profile = _navigation_profile_of(data)
	var root := EntityParts.component_root(self)
	health = EntityParts.add_health(root, data.max_health, data.armor_class, data.is_repairable(), world)
	health.on_destroyed.connect(func() -> void: died.emit(self))
	var selectable := EntityParts.add_selectable(self, root, data.radius * 1.3)
	if data.kind == UnitData.Kind.SOLDIER:
		downed = EntityParts.add_downed(root, health, world.catalog.rules)
		downed.downed.connect(func(_source: int) -> void:
			_lie(true)
			went_down.emit(self))
		downed.rescued.connect(func(_rescuer: int) -> void:
			_lie(false)
			rescued.emit(self))
	HealthBar.attach(self, health, selectable, VisualRegistry.unit_height(data) + 0.7, 1.2 + data.radius, downed)
	_effect = EffectMarker.attach(self, VisualRegistry.unit_height(data) + 1.7, data.radius * 1.3)
	weapon = world.combat.create_weapon(data)
	EntityParts.add_component(root, weapon, "Weapon")
	var shape := CylinderShape3D.new()
	shape.radius = maxf(data.radius * 1.2, 0.9)
	shape.height = data.height
	EntityParts.add_pick_body(self, shape, data.height, GameIds.LAYER_UNITS)
	_visual = VisualRegistry.unit(data)
	add_child(_visual)
	brain = UnitBrain.new(self, world)


func ground() -> Vector2:
	return Vector2(global_position.x, global_position.z)


## Neither dead nor down.
func is_alive() -> bool:
	return health.is_alive() and not is_down()


func is_down() -> bool:
	return downed != null and downed.is_downed()


## Shows the status effect on the unit; null for none.
func show_effect(effect: EffectData) -> void:
	_effect.show_effect(effect)


## Orders the unit to a ground position in its own domain.
func go_to(point: Vector2) -> void:
	move(Vector3(point.x, data.altitude, point.y))


func _process(delta: float) -> void:
	_visual.rotation.x = lerp_angle(_visual.rotation.x, -PI / 2.0 if is_down() else 0.0, minf(1.0, TURN_SPEED * delta))
	if is_down():
		return
	if mover != null and mover.facing.length_squared() > 0.01:
		face(mover.facing, delta)
	_step(delta)


func _lie(value: bool) -> void:
	for part in _visual.find_children("*", "Sprite3D", true, false):
		if part is SpriteStandIn:
			part.set_lying(value)


# Stands in for a walking animation: people rise and fall with their steps.
func _step(delta: float) -> void:
	var here := ground()
	var speed := here.distance_to(_last_ground) / maxf(delta, 0.001)
	_last_ground = here
	if data.kind in [UnitData.Kind.WORKER, UnitData.Kind.SOLDIER]:
		_stride += speed * delta * STEPS_PER_METRE
		var height := absf(sin(_stride)) * STEP_HEIGHT if speed > 0.3 else 0.0
		_visual.position.y = lerpf(_visual.position.y, height, minf(1.0, delta * 15.0))


func face(direction: Vector2, delta: float) -> void:
	_visual.rotation.y = lerp_angle(_visual.rotation.y, atan2(direction.x, direction.y), minf(1.0, TURN_SPEED * delta))


func _on_command_issued(command: String, target: Variant, context: Dictionary) -> void:
	if is_alive():
		brain.receive_command(StringName(command), target, context.get("policy", Command.POLICY_REPLACE))


static func _movement_profile_of(unit_data: UnitData) -> MovementProfile:
	if not _movement_profiles.has(unit_data.id):
		var profile := MovementProfile.new()
		profile.max_speed = unit_data.speed
		profile.max_acceleration = unit_data.acceleration
		profile.agent_radius = unit_data.radius
		profile.separation_radius = unit_data.radius * 2.2
		profile.arrival_radius = maxf(1.0, unit_data.radius * 1.5)
		profile.arrival_tolerance = 0.3
		profile.waypoint_tolerance = maxf(0.5, unit_data.radius * 0.5)
		_movement_profiles[unit_data.id] = profile
	return _movement_profiles[unit_data.id]


static func _navigation_profile_of(unit_data: UnitData) -> NavigationProfile:
	if not _navigation_profiles.has(unit_data.domain):
		var profile := NavigationProfile.new()
		profile.domain = unit_data.domain
		profile.dimension = 3
		_navigation_profiles[unit_data.domain] = profile
	return _navigation_profiles[unit_data.domain]
