class_name GroupCommands
extends CommandManager
## Cohors' command manager with the formations of this game: the player chooses the shape, each role has its row, and
## a group walks at the speed of its slowest member.

const PACE := "pace"
## How far behind a wall those wait who found no place at it, in metres.
const BEHIND_WALL := 4.0

signal shape_changed(shape: GroupFormation.Shape)

var shape := GroupFormation.Shape.LINE
## Set by the match; without it, walls are ground like any other.
var cover: CoverService


func next_shape() -> void:
	shape = (shape + 1) % GroupFormation.Shape.size() as GroupFormation.Shape
	shape_changed.emit(shape)


func build_formation_commands(recipient_ids: Array[int], layout: FormationLayout, anchor: Variant,
		facing: Variant = null, order_type: StringName = Command.MOVE) -> Array[Command]:
	var world := _view()
	var group: Array[GameUnit] = []
	var others: Array[int] = []
	for id in recipient_ids:
		var unit := world.resolve(id) as GameUnit
		if unit != null and unit.is_alive() and unit.team == team:
			if not group.has(unit):
				group.append(unit)
		else:
			others.append(id)
	# What this game does not place is refused with a reason, as Cohors does it.
	var commands: Array[Command] = []
	if not others.is_empty():
		commands = super(others, layout, anchor, facing, order_type)
	var places := places_of(group, Vector2(anchor.x, anchor.z), facing)
	var pace := GroupFormation.pace_of(group)
	var slot := 0
	for id: int in places:
		var place: Vector2 = places[id]
		var command := Command.create(order_type, team, [id] as Array[int], EntityId.INVALID, Vector3(place.x, anchor.y, place.y))
		command.payload = {"formation_slot": slot, PACE: pace}
		commands.append(command)
		slot += 1
	return commands


## Where each of `group` would go for an order to `point`. On a low wall, those who take cover line up behind it, on the
## side they come from; who finds no place there waits behind them.
func places_of(group: Array[GameUnit], point: Vector2, facing: Variant = null) -> Dictionary:
	var world := _view()
	var wall := cover.wall_at(point) if cover != null else Rect2i()
	if not wall.has_area() or group.is_empty():
		return GroupFormation.places(group, shape, point, world, facing)
	var centre: Vector2 = group.reduce(func(sum: Vector2, unit: GameUnit) -> Vector2: return sum + unit.ground(), Vector2.ZERO) / group.size()
	var found := {}
	var free := cover.places_behind(wall, centre, point)
	var takers := group.filter(func(unit: GameUnit) -> bool: return unit.data.takes_cover() and GroupFormation.row_of(unit) != GroupFormation.Row.REAR)
	takers.sort_custom(func(a: GameUnit, b: GameUnit) -> bool: return a.entity_id < b.entity_id)
	for place in free:
		if takers.is_empty():
			break
		var nearest: GameUnit = takers.reduce(func(best: GameUnit, unit: GameUnit) -> GameUnit:
			return unit if unit.ground().distance_to(place) < best.ground().distance_to(place) else best)
		found[nearest.entity_id] = place
		takers.erase(nearest)
	var rest: Array[GameUnit] = group.filter(func(unit: GameUnit) -> bool: return not found.has(unit.entity_id))
	var back := point.direction_to(centre)
	found.merge(GroupFormation.places(rest, shape, point + back * BEHIND_WALL, world, -back))
	return found
