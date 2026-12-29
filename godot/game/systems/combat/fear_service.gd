class_name FearService
extends RefCounted
## What a fight does to the people in it (GDD: Fear). Wounds, fire and comrades who fall add fear; it fades in peace.
## Cohors' suppression field adds it up and says who has crossed a limit, because it is the same kind of value.

const SHAKEN := &"shaken"
const PANIC := &"panic"
## Comrades nearby are counted this often, in ticks.
const COUNT_TICKS := 15

## What adds fear is reported here.
var field := SuppressionBridge.new()

var _world: MatchWorld
var _ticks := 0


func _init(world: MatchWorld) -> void:
	_world = world
	var rules := world.catalog.rules
	field.recovery_delay = rules.fear_delay
	field.recovery_rate = rules.fear_recovery / 100.0
	world.abilities.hold_while(field, SHAKEN, rules.shaken_enter / 100.0, rules.shaken_exit / 100.0)
	world.abilities.hold_while(field, PANIC, rules.panic_enter / 100.0, rules.panic_exit / 100.0)
	field.threshold_entered.connect(func(id: int, limit: StringName) -> void: _on_limit(id, limit, true))
	field.threshold_exited.connect(func(id: int, limit: StringName) -> void: _on_limit(id, limit, false))
	world.unit_downed.connect(func(unit: GameUnit) -> void: _on_fallen(unit))
	world.unit_died.connect(func(unit: GameUnit) -> void:
		if not unit.data.is_on_foot() or unit.data.is_worker():
			_on_fallen(unit))


## Vehicles and creatures know no fear.
func open(unit: GameUnit) -> void:
	if unit.data.suppression_resistance < 100:
		field.track(unit.entity_id, unit.team, _share_of(unit, 0))


func forget(unit: GameUnit) -> void:
	field.entities_destroyed([unit.entity_id])


## From 0 to 1.
func of(unit: GameUnit) -> float:
	return field.get_suppression(unit.entity_id)


func is_shaken(unit: GameUnit) -> bool:
	return field.is_in(unit.entity_id, SHAKEN)


func is_panicking(unit: GameUnit) -> bool:
	return field.is_in(unit.entity_id, PANIC)


## Being wounded frightens by the share of the health that it took.
func report_wound(unit: GameUnit, amount: int, source: int) -> void:
	var fear := float(amount) / unit.health.max_health * _world.catalog.rules.fear_of_wounds / 100.0
	field.report_shot(source, _other(unit.team), unit.entity_id, unit.global_position, fear, 0.0)


## Once per simulation tick, before the orders.
func tick(units: Array[GameUnit]) -> void:
	_ticks += 1
	var ids := PackedInt64Array()
	var positions := PackedVector3Array()
	for unit in units:
		ids.append(unit.entity_id)
		positions.append(unit.global_position)
	field.set_positions(ids, positions)
	for unit in units:
		if (_ticks + unit.entity_id) % COUNT_TICKS == 0 and field.is_tracked(unit.entity_id):
			field.set_resistance(unit.entity_id, _share_of(unit, _comrades_near(unit)))
			if _world.suppression.is_under_fire(unit):
				var fear := _world.catalog.rules.fear_of_fire / 100.0 * COUNT_TICKS / GameIds.TICKS_PER_SECOND
				field.report_shot(EntityId.INVALID, _other(unit.team), unit.entity_id, unit.global_position, fear, 0.0)
	field.step(1.0 / GameIds.TICKS_PER_SECOND)


func _on_fallen(unit: GameUnit) -> void:
	var rules := _world.catalog.rules
	field.report_impact(EntityId.INVALID, _other(unit.team), unit.global_position, rules.fear_of_loss / 100.0, rules.fear_radius)


# The share of a fright that reaches the unit: its own nerves, and the comrades around it.
func _share_of(unit: GameUnit, comrades: int) -> float:
	var rules := _world.catalog.rules
	var company := 1.0 - minf(comrades * rules.courage_per_comrade, rules.courage_most) / 100.0
	return (1.0 - unit.data.suppression_resistance / 100.0) * company


func _comrades_near(unit: GameUnit) -> int:
	var radius := _world.catalog.rules.fear_radius
	return _world.units.filter(func(other: GameUnit) -> bool:
		return other != unit and other.team == unit.team and not other.data.is_worker() and not is_panicking(other) \
				and other.ground().distance_to(unit.ground()) <= radius).size()


func _on_limit(id: int, limit: StringName, is_entered: bool) -> void:
	var unit := _world.registry.resolve(id) as GameUnit
	if unit == null or not unit.is_alive() or limit != PANIC:
		return
	if is_entered:
		unit.brain.panic()
	else:
		unit.brain.calm_down()


static func _other(team: int) -> int:
	return GameIds.ENEMY if team == GameIds.PLAYER else GameIds.PLAYER
