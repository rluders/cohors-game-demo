class_name GameUnit
extends UnitEntity
## A unit of the game: a Cohors UnitEntity configured from UnitData. Cohors moves it and resolves its attacks;
## the UnitBrain decides what it does next.

signal died(unit: GameUnit)
## It is down, and dies unless a comrade helps in time.
signal went_down(unit: GameUnit)
signal rescued(unit: GameUnit)
## It gave health to a comrade.
signal healed(patient: GameUnit, amount: int)

const FALL_SPEED := 10.0
## The light of healing stays this long after the last help, in seconds.
const CARE_SECONDS := 0.8
## How far behind the healer a comrade lies who is dragged, in metres.
const DRAG_ROPE := 1.1
const STEP_HEIGHT := 0.11
const STEPS_PER_METRE := 2.6

@export var data: UnitData

var health: DamageableComponent
## Null for everything that is destroyed at once.
var downed: DownedComponent
var weapon: AttackComponent
var brain: UnitBrain
## The comrade it drags to safety; null most of the time.
var drags: GameUnit
## Read by VisionManager: what an enemy remembers about this unit (MemoryService.kind_of).
var memory_kind: int

var _visual: Node3D
## Null for models without clips.
var _animator: UnitAnimator
var _motion: UnitMotion
var _moving_parts: Array[GeometryInstance3D] = []
## How far a model without clips has fallen over, 0 to 1.
var _fallen := 0.0
## Where the last attack went, and for how long the unit still looks there.
var _aim := Vector2.ZERO
var _aim_left := 0.0
var _care: GPUParticles3D
var _care_left := 0.0
var _effect: EffectMarker
var _stride := 0.0
var _lift := 0.0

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
	health = EntityParts.add_health(root, data.max_health, data.armor_class, data.is_repairable() or data.is_on_foot(), world)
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
	_motion = UnitMotion.new(self, _visual, data)
	_moving_parts = AssetLook.moving_parts(_visual, data.asset_id)
	_animator = UnitAnimator.attach(_visual, weapon, health, data.asset_id)
	weapon.attack_performed.connect(_look_at_target)
	brain = UnitBrain.new(self, world)


func ground() -> Vector2:
	return Vector2(global_position.x, global_position.z)


## Neither dead nor down.
func is_alive() -> bool:
	return health.is_alive() and not is_down()


func is_down() -> bool:
	return downed != null and downed.is_downed()


func health_share() -> float:
	return float(health.current_health) / health.max_health


## Whether a healer can do something for it.
func is_wounded() -> bool:
	return data.is_on_foot() and is_alive() and health.current_health < health.max_health


## Pulls the comrade it drags after itself, like on a short rope. Called once per tick.
func pull() -> void:
	var way := drags.ground() - ground()
	if way.length() > DRAG_ROPE:
		drags.mover.spatial.apply_transform(ground() + way.normalized() * DRAG_ROPE, way)


## Gives health to a comrade beside it.
func heal(patient: GameUnit, amount: int) -> void:
	var given := patient.health.repair(amount)
	show_treatment(patient)
	healed.emit(patient, given)


## Turns to `patient` and plays the clip of healing, also while a comrade is brought back to their feet.
func show_treatment(patient: GameUnit) -> void:
	_look_at_target(patient, 0)
	patient.show_care()
	if _animator != null:
		_animator.show_heal()


## The light of healing on this unit, for a moment.
func show_care() -> void:
	if _care == null:
		_care = AssetEffect.create(&"care", data.radius * 2.0)
		if _care == null:
			return
		_care.position.y = data.height * 0.25
		add_child(_care)
	_care.emitting = true
	_care_left = CARE_SECONDS


## Shows the status effect on the unit; null for none.
func show_effect(effect: EffectData) -> void:
	_effect.show_effect(effect)


## Orders the unit to a ground position in its own domain.
func go_to(point: Vector2) -> void:
	_aim_left = 0.0
	move(Vector3(point.x, data.altitude, point.y))


func _process(delta: float) -> void:
	# A model with clips falls by itself.
	var lies := is_down() and _animator == null
	_fallen = lerpf(_fallen, 1.0 if lies else 0.0, minf(1.0, FALL_SPEED * delta))
	if not is_down():
		_aim_left -= delta
		if drags != null:
			_motion.turn_to(drags.ground() - ground(), delta)
		elif _aim_left > 0.0:
			_motion.turn_to(_aim, delta)
		elif mover != null:
			_motion.turn_to(mover.facing, delta)
		_step(delta)
	_motion.follow(delta, _lift, _fallen)
	if _care_left > 0.0:
		_care_left -= delta
		if _care_left <= 0.0:
			_care.emitting = false
	for part in _moving_parts:
		part.set_instance_shader_parameter(&"gait", Vector2(_motion.beat, _motion.effort))


func _lie(value: bool) -> void:
	if _animator != null:
		_animator.set_down(value)
	for part in _visual.find_children("*", "Sprite3D", true, false):
		if part is SpriteStandIn:
			part.set_lying(value)


# Stands in for a walking animation: people rise and fall with their steps.
func _step(delta: float) -> void:
	var speed := _motion.speed
	if _animator != null:
		_animator.set_speed(speed, drags != null)
	elif data.kind in [UnitData.Kind.WORKER, UnitData.Kind.SOLDIER]:
		_stride += speed * delta * STEPS_PER_METRE
		var height := absf(sin(_stride)) * STEP_HEIGHT if speed > 0.3 else 0.0
		_lift = lerpf(_lift, height, minf(1.0, delta * 15.0))


func _look_at_target(target: Node, _applied: int) -> void:
	if target is Node3D:
		var way := (target as Node3D).global_position - global_position
		_aim = Vector2(way.x, way.z)
		_aim_left = weapon.cooldown + 0.3 if _aim.length_squared() > 0.01 else 0.0


func _on_command_issued(command: String, target: Variant, context: Dictionary) -> void:
	if is_alive():
		brain.receive_command(StringName(command), target, context.get("policy", Command.POLICY_REPLACE),
				context.get("payload", {}).get(GroupCommands.PACE, 0.0))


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
