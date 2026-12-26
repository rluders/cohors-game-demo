class_name SuppressionService
extends RefCounted
## Fire that lands on or near soldiers and workers keeps their heads down (GDD: Suppression). Cohors adds it up, lets it
## fade and says who is under fire; what a shot is worth, and how much a wall takes off, comes from the game data.

const UNDER_FIRE := &"under_fire"

## What the weapons report to.
var field := SuppressionBridge.new()

var _world: MatchWorld


func _init(world: MatchWorld) -> void:
	_world = world
	var rules := world.catalog.rules
	field.recovery_delay = rules.suppression_delay
	field.recovery_rate = rules.suppression_recovery / 100.0
	world.abilities.hold_while(field, UNDER_FIRE, rules.suppression_enter / 100.0, rules.suppression_exit / 100.0)
	field.set_hit_multiplier(_after_cover)


## Vehicles and creatures do not care, so they are not tracked at all.
func open(unit: GameUnit) -> void:
	if unit.data.suppression_resistance < 100:
		field.track(unit.entity_id, unit.team, 1.0 - unit.data.suppression_resistance / 100.0)


func forget(unit: GameUnit) -> void:
	field.entities_destroyed([unit.entity_id])


func is_under_fire(unit: GameUnit) -> bool:
	return field.is_in(unit.entity_id, UNDER_FIRE)


## Once per simulation tick, before anyone fires.
func tick(units: Array[GameUnit]) -> void:
	var ids := PackedInt64Array()
	var positions := PackedVector3Array()
	for unit in units:
		ids.append(unit.entity_id)
		positions.append(unit.global_position)
	field.set_positions(ids, positions)
	field.step(1.0 / GameIds.TICKS_PER_SECOND)


func _after_cover(target: int, source: int, _impact: Vector3) -> float:
	var shooter := _world.registry.resolve(source) as GameUnit
	var unit := _world.registry.resolve(target) as GameUnit
	if shooter == null or unit == null or not shooter.data.is_stopped_by_cover():
		return 1.0
	return lerpf(_world.catalog.rules.cover_suppression_percent / 100.0, 1.0, _world.cover.exposure(shooter, unit))
