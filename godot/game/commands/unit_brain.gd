class_name UnitBrain
extends RefCounted
## Carries out one unit's orders (GDD: Combat orders, Economy, Construction). The player's commands and the AI
## both end here, so both play by the same rules. MatchWorld calls tick() once per simulation tick.

const STRUCTURE_SCAN_TICKS := 10
const REPATH_TICKS := 10
## A chased target must move this far before a new path is requested.
const REPATH_DISTANCE := 1.0
const APPROACH_GAP := 0.7
## A soldier in a fight looks again whether its place protects it this often.
const COVER_TICKS := 15
const RESCUE_SCAN_TICKS := 10

signal order_changed

## The order being carried out; null while idle.
var order: UnitOrder

var _unit: GameUnit
var _world: MatchWorld
var _queue: Array[UnitOrder] = []
var _tick := 0
var _path_goal := Vector2.INF
var _mode_pending := false
# What an idle, holding or attack-moving unit is shooting at when no enemy unit is around.
var _structure: GameBuilding
var _last_seen := Vector2.INF
var _repair_health := 0.0
# The place behind a wall the unit goes to or stands on.
var _cover := Vector2.INF


func _init(unit: GameUnit, world: MatchWorld) -> void:
	_unit = unit
	_world = world
	_unit.weapon.acquisition_move_requested.connect(_on_chase)
	_unit.weapon.acquisition_stopped.connect(func() -> void: _halt())


func is_in_cover() -> bool:
	return _cover != Vector2.INF and _unit.ground().distance_to(_cover) < 0.5


func is_idle() -> bool:
	return order == null


## Replaces what the unit is doing, or appends when `queued`.
func give(new_order: UnitOrder, queued := false) -> void:
	if queued and order != null:
		_queue.append(new_order)
		return
	_queue.clear()
	_begin(new_order)


## Carries out `new_order` first and then goes on with what the unit was doing.
func interject(new_order: UnitOrder) -> void:
	if order != null and order.type != UnitOrder.Type.ABILITY:
		_queue.push_front(order)
	_begin(new_order)


## Drops every order and stands still.
func stop() -> void:
	_queue.clear()
	_begin(null)


## A Cohors command (player input) for this unit.
func receive_command(command: StringName, target: Variant, policy: int) -> void:
	var queued := policy == Command.POLICY_APPEND
	match command:
		Command.MOVE:
			give(UnitOrder.to_point(UnitOrder.Type.MOVE, _plane(target)), queued)
		Command.ATTACK_MOVE:
			give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, _plane(target)), queued)
		Command.HOLD:
			give(UnitOrder.hold(), queued)
		Command.STOP:
			stop()
		Command.ATTACK, Command.FOLLOW:
			give(order_for(target), queued)


## What "right-click this entity" means for this unit.
func order_for(target: Node3D) -> UnitOrder:
	var worker := _unit.data.is_worker()
	if target is ResourceNode:
		return UnitOrder.on_target(UnitOrder.Type.GATHER, target) if worker else _beside(target)
	if target is GameBuilding:
		if target.team != _unit.team:
			return UnitOrder.on_target(UnitOrder.Type.ATTACK, target)
		if worker and not target.is_completed:
			return UnitOrder.on_target(UnitOrder.Type.BUILD, target)
		if worker and target.health.current_health < target.health.max_health:
			return UnitOrder.on_target(UnitOrder.Type.REPAIR, target)
		return _beside(target)
	if target is GameUnit and target != _unit:
		if target.team != _unit.team:
			return UnitOrder.on_target(UnitOrder.Type.ATTACK, target)
		if target.is_down() and _can_rescue():
			return UnitOrder.on_target(UnitOrder.Type.RESCUE, target)
		if worker and target.data.is_repairable() and target.health.current_health < target.health.max_health:
			return UnitOrder.on_target(UnitOrder.Type.REPAIR, target)
	return _beside(target)


func tick() -> void:
	_tick += 1
	if _mode_pending:
		_apply_order_mode()
	if order == null:
		_use_cover(_unit.weapon.get_acquired_target())
		if not _engage_structures(_unit.data.acquisition_radius):
			_look_for_the_fallen()
		return
	match order.type:
		UnitOrder.Type.MOVE:
			if not _unit.is_moving():
				_finish()
		UnitOrder.Type.ATTACK_MOVE:
			_tick_attack_move()
		UnitOrder.Type.ATTACK:
			_tick_attack()
		UnitOrder.Type.HOLD:
			_engage_structures(_unit.data.attack_range)
		UnitOrder.Type.GATHER:
			if not _world.harvest.is_working(_unit):
				_finish()
		UnitOrder.Type.BUILD:
			_tick_build()
		UnitOrder.Type.REPAIR:
			_tick_repair()
		UnitOrder.Type.ABILITY:
			_tick_ability()
		UnitOrder.Type.RESCUE:
			_tick_rescue()


func _begin(new_order: UnitOrder) -> void:
	if order != null and order.type == UnitOrder.Type.GATHER:
		_world.harvest.stop(_unit)
	if order != null and order.type == UnitOrder.Type.RESCUE and order.target_exists():
		order.target.downed.end_rescue(_unit)
	order = new_order
	_structure = null
	_last_seen = Vector2.INF
	_path_goal = Vector2.INF
	_repair_health = 0.0
	_leave_cover()
	_unit.stop()
	_apply_stance()
	if order != null:
		match order.type:
			UnitOrder.Type.MOVE, UnitOrder.Type.ATTACK_MOVE:
				_travel(order.point)
			UnitOrder.Type.GATHER:
				if not order.target_exists() or not _world.harvest.start(_unit, order.target):
					order = null
	order_changed.emit()


func _finish() -> void:
	_begin(_queue.pop_front() if not _queue.is_empty() else null)


# --- Combat -------------------------------------------------------------------------------------------------

func _apply_stance() -> void:
	var weapon := _unit.weapon
	# Leaving and rejoining the feed makes the unit's current position its new anchor.
	weapon.stance = UnitStances.Stance.PASSIVE
	if _unit.data.is_worker():
		return
	if order == null or order.type == UnitOrder.Type.ATTACK_MOVE:
		weapon.stance = UnitStances.Stance.AGGRESSIVE
	elif order.type == UnitOrder.Type.HOLD:
		weapon.stance = UnitStances.Stance.HOLD
	_mode_pending = order != null and order.type == UnitOrder.Type.ATTACK_MOVE


# The feed knows the unit only after its next step, so this is retried until it does.
func _apply_order_mode() -> void:
	_mode_pending = not _world.combat.feed.bridge.set_order_mode(_unit.entity_id, UnitStances.Order.ATTACK_MOVE)


func _on_chase(point: Vector2, _target: Node) -> void:
	if order == null or order.type == UnitOrder.Type.ATTACK_MOVE:
		_structure = null
		_travel(point)


func _tick_attack_move() -> void:
	var enemy := _unit.weapon.get_acquired_target()
	if _use_cover(enemy):
		return
	if enemy != null:
		_structure = null
		# In range: stand and fire. Out of range: Cohors asks for the chase through _on_chase.
		if _unit.weapon.target_in_range(enemy):
			_halt()
		elif not _unit.is_moving() or _tick % REPATH_TICKS == 0:
			_travel(enemy.ground())
		return
	if _engage_structures(_unit.data.acquisition_radius) or _look_for_the_fallen():
		return
	if _path_goal != order.point:
		_travel(order.point)
	elif not _unit.is_moving():
		_finish()


func _tick_attack() -> void:
	if not order.target_exists() or not order.target.is_alive():
		_finish()
		return
	if not _world.is_visible_to(_unit.team, order.target):
		if _last_seen != Vector2.INF:
			if _path_goal != _last_seen:
				_travel(_last_seen)
			elif not _unit.is_moving():
				_finish()
		else:
			_finish()
		return
	_last_seen = order.target.ground()
	_engage(order.target)


# In a fight a rifleman looks for a place behind a wall and fires from there. True while it has one.
func _use_cover(target: Node) -> bool:
	var enemy := target as GameUnit
	if enemy == null or not _unit.data.takes_cover() or _unit.data.fire_policy != UnitData.FirePolicy.DIRECT or not enemy.data.is_stopped_by_cover() \
			or not _unit.weapon.target_in_range(enemy):
		_leave_cover()
		return false
	if (_tick + _unit.entity_id) % COVER_TICKS == 0 and not (_cover != Vector2.INF and _world.cover.protects(_cover, _unit, enemy)):
		_cover = _world.cover.take_place(_unit, enemy)
		if _cover != Vector2.INF:
			_travel(_cover)
	return _cover != Vector2.INF


func _leave_cover() -> void:
	if _cover != Vector2.INF:
		_cover = Vector2.INF
		_path_goal = Vector2.INF
		_world.cover.release(_unit)


# Closes in until the ability can be used, uses it, and is done.
func _tick_ability() -> void:
	var ability := _world.abilities.of(_unit)
	var is_aimed_at_unit := ability.target != AbilityData.Target.POINT
	if is_aimed_at_unit and not order.target_exists():
		_finish()
		return
	var goal: Vector2 = order.target.ground() if is_aimed_at_unit else order.point
	if not _world.abilities.aim_problem(ability, _unit.team, order.target if is_aimed_at_unit else null, goal).is_empty():
		_finish()
	elif _world.abilities.reaches(_unit, order.target if is_aimed_at_unit else null, goal):
		_halt()
		_world.abilities.cast(_unit, order.target if is_aimed_at_unit else null, goal)
		_finish()
	elif _path_goal == Vector2.INF or (_tick % REPATH_TICKS == 0 and goal.distance_to(_path_goal) > REPATH_DISTANCE):
		_travel(goal)
	elif not _unit.is_moving():
		# As close as it gets: a fixed point will not come nearer.
		if is_aimed_at_unit:
			_travel(goal)
		else:
			_finish()


# Fires at `target`, moving closer when it is out of range or behind cover.
func _engage(target: Node3D) -> void:
	match _world.combat.try_attack(_unit, target):
		CombatService.Attack.TOO_FAR, CombatService.Attack.BLOCKED:
			var goal: Vector2 = _beside(target).point if target is GameBuilding else target.ground()
			if _path_goal == Vector2.INF or (_tick % REPATH_TICKS == 0 and goal.distance_to(_path_goal) > REPATH_DISTANCE) or not _unit.is_moving():
				_travel(goal)
		CombatService.Attack.IMPOSSIBLE:
			_finish()
		_:
			_halt()


# Units come before structures: the Cohors feed only offers units, and structures are looked for here while it has
# none. True while one is engaged.
func _engage_structures(reach: float) -> bool:
	if _unit.data.is_worker() or _unit.weapon.get_acquired_target() != null:
		_structure = null
		return false
	if _structure != null and (not is_instance_valid(_structure) or not _structure.is_alive()):
		_structure = null
	if _structure == null and _tick % STRUCTURE_SCAN_TICKS == 0:
		_structure = _world.combat.nearest_structure(_unit, reach)
	if _structure == null:
		return false
	if order != null and order.type == UnitOrder.Type.HOLD:
		_world.combat.try_attack(_unit, _structure)
	else:
		_engage(_structure)
	return true


# --- Work ---------------------------------------------------------------------------------------------------

func _tick_build() -> void:
	if not order.target_exists() or order.target.is_completed:
		var previous := _world.harvest.last_node_of(_unit)
		_finish()
		if order == null and previous != null:
			give(UnitOrder.on_target(UnitOrder.Type.GATHER, previous))
		return
	if _reach(order.target.footprint()):
		_world.construction.contribute(_unit, order.target)


func _tick_repair() -> void:
	if not order.target_exists() or not order.target.is_alive() or order.target.health.current_health >= order.target.health.max_health:
		_finish()
		return
	var target := order.target
	var area: Rect2 = target.footprint() if target is GameBuilding else Rect2(target.ground(), Vector2.ZERO).grow(target.data.radius)
	if not _reach(area):
		return
	var rules := _world.catalog.rules
	_repair_health += float(rules.repair_health_per_second) / GameIds.TICKS_PER_SECOND
	if _repair_health >= rules.repair_health_per_material:
		_repair_health -= rules.repair_health_per_material
		if not _world.ledger.spend(_unit.team, {GameIds.MATERIALS: 1}):
			_finish()
			return
		target.health.repair(rules.repair_health_per_material)


# --- Rescue -------------------------------------------------------------------------------------------------

func _can_rescue() -> bool:
	return _unit.data.kind in [UnitData.Kind.SOLDIER, UnitData.Kind.WORKER]


# A soldier with nobody to shoot at helps a comrade close by, then goes on. True when it found one.
func _look_for_the_fallen() -> bool:
	if _unit.data.kind != UnitData.Kind.SOLDIER or _unit.weapon.get_acquired_target() != null \
			or (_tick + _unit.entity_id) % RESCUE_SCAN_TICKS != 0:
		return false
	var comrade := _world.fallen_near(_unit, _world.catalog.rules.rescue_search_radius)
	if comrade == null:
		return false
	interject(UnitOrder.on_target(UnitOrder.Type.RESCUE, comrade))
	return true


func _tick_rescue() -> void:
	if not order.target_exists() or not order.target.is_down():
		_finish()
		return
	var comrade: GameUnit = order.target
	if comrade.downed.get_rescuers().has(_unit.entity_id):
		return
	if comrade.downed.begin_rescue(_unit).is_empty():
		_halt()
	elif _path_goal == Vector2.INF:
		_travel(comrade.ground())
	elif not _unit.is_moving():
		# As close as it gets.
		_finish()


# Walks to the edge of `area`; true once the unit can work on it.
func _reach(area: Rect2) -> bool:
	if NavigationService.distance_to(area, _unit.ground()) <= _world.catalog.rules.interaction_range:
		_halt()
		return true
	if not _unit.is_moving():
		var goal := _world.navigation.approach(_unit.data.domain, _unit.ground(), area, APPROACH_GAP)
		if goal == Vector2.INF:
			_finish()
		else:
			_travel(goal)
	return false


# --- Movement -----------------------------------------------------------------------------------------------

func _travel(goal: Vector2) -> void:
	_path_goal = goal
	# A goal the unit cannot stand on becomes the nearest place it can.
	var reachable := _world.navigation.nearest_free(_unit.data.domain, goal)
	if reachable != Vector2.INF:
		_unit.go_to(reachable)


func _halt() -> void:
	_path_goal = Vector2.INF
	if _unit.is_moving():
		_unit.stop()


func _beside(target: Node3D) -> UnitOrder:
	var at := Vector2(target.global_position.x, target.global_position.z)
	if target is GameBuilding or target is ResourceNode:
		var edge := _world.navigation.approach(_unit.data.domain, _unit.ground(), target.footprint(), APPROACH_GAP + _unit.data.radius)
		at = edge if edge != Vector2.INF else at
	return UnitOrder.to_point(UnitOrder.Type.MOVE, at)


static func _plane(target: Variant) -> Vector2:
	return Vector2(target.x, target.z) if target is Vector3 else target
