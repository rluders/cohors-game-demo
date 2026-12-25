class_name AbilityOrders
extends RefCounted
## Takes the ability orders of the CommandManager in place of an AbilityRuntimeBridge. The bridge lets one unit cast
## where it stands; here the best placed of the selected units walks into range and pays (GDD: Abilities).

## Every unit has one ability.
const SLOT := 0

## The units the player chose the ability for.
var units: Array[GameUnit] = []

var _world: MatchWorld
var _report: Callable


## `report` is called with the problem, or "" when the order was given.
func setup(world: MatchWorld, report: Callable) -> void:
	_world = world
	_report = report


func submit(_owner: int, _slot: int, _kind: int, target: int, x: float, y: float) -> void:
	use(_world.registry.resolve(target) as GameUnit if EntityId.is_valid(target) else null, Vector2(x, y))


func use(target: GameUnit, point: Vector2) -> void:
	var alive := units.filter(func(unit: Variant) -> bool: return is_instance_valid(unit) and unit.is_alive())
	_report.call(_world.abilities.use(alive, target, point))
