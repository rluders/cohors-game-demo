class_name SquadService
extends RefCounted
## Squads (GDD: Squads): soldiers who are selected and ordered together. Cohors keeps the membership, one squad for each
## soldier at most; who may join, and when a squad ends, is decided here.

const SMALLEST := 2
const LARGEST := 12
## A soldier who gets up this far from the squad goes back to it, in metres.
const APART := 6.0
const NONE := 0

signal changed

var _world: MatchWorld
var _registry := SquadRegistryBridge.new()
# The handle of each squad by its number, in the order they were formed.
var _squads := {}


func _init(world: MatchWorld) -> void:
	_world = world


func open(unit: GameUnit) -> void:
	_registry.set_alive(unit.entity_id, true)


## Makes one squad of `units`; they leave the squads they were in. Says why not otherwise.
func form(units: Array[GameUnit]) -> String:
	var members := units.filter(func(unit: GameUnit) -> bool: return unit.is_alive() and not unit.data.is_worker())
	if members.size() < SMALLEST:
		return "A squad needs at least %d soldiers" % SMALLEST
	if members.size() > LARGEST:
		return "A squad has at most %d soldiers" % LARGEST
	for unit: GameUnit in members:
		_leave(unit)
	var squad := _registry.create_squad(0)
	for unit: GameUnit in members:
		var has_joined := squad.add(unit.entity_id)
		assert(has_joined, "%s cannot join a squad" % unit.name)
	_squads[squad.get_squad()] = squad
	changed.emit()
	return ""


func dissolve(squad: int) -> void:
	if _squads.erase(squad):
		_registry.dissolve(squad)
		changed.emit()


## The number of the squad of `unit`, or NONE.
func of(unit: GameUnit) -> int:
	return _registry.squad_of(unit.entity_id)


## Everybody in the squad, also those who are down.
func members(squad: int) -> Array[GameUnit]:
	var found: Array[GameUnit] = []
	if _squads.has(squad):
		for id: int in _squads[squad].get_members():
			var unit := _world.registry.resolve(id) as GameUnit
			if unit != null:
				found.append(unit)
	return found


func squads_of(team: int) -> Array[int]:
	var found: Array[int] = []
	for squad: int in _squads:
		var all := members(squad)
		if not all.is_empty() and all[0].team == team:
			found.append(squad)
	return found


## `ids` and everybody who is in a squad with one of them.
func complete(ids: Array[int]) -> Array[int]:
	var found := ids.duplicate()
	for id in ids:
		var unit := _world.registry.resolve(id) as GameUnit
		if unit != null and of(unit) != NONE:
			for comrade in members(of(unit)):
				if comrade.is_alive() and not found.has(comrade.entity_id):
					found.append(comrade.entity_id)
	return found


## Somebody who was helped up goes back to the others.
func rejoin(unit: GameUnit) -> void:
	var others := members(of(unit)).filter(func(comrade: GameUnit) -> bool: return comrade != unit and comrade.is_alive())
	if others.is_empty():
		return
	var nearest: GameUnit = others.reduce(func(best: GameUnit, comrade: GameUnit) -> GameUnit:
		return comrade if comrade.ground().distance_to(unit.ground()) < best.ground().distance_to(unit.ground()) else best)
	var order := nearest.brain.order
	if order != null and order.type in [UnitOrder.Type.MOVE, UnitOrder.Type.ATTACK_MOVE]:
		unit.brain.give(UnitOrder.to_point(order.type, order.point))
	elif nearest.ground().distance_to(unit.ground()) > APART:
		unit.brain.give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, nearest.ground()))


func forget(unit: GameUnit) -> void:
	_leave(unit)
	_registry.set_alive(unit.entity_id, false)


func _leave(unit: GameUnit) -> void:
	var squad := of(unit)
	if squad == NONE:
		return
	_registry.notify_destroyed(unit.entity_id)
	_registry.set_alive(unit.entity_id, true)
	if members(squad).size() < SMALLEST:
		dissolve(squad)
	else:
		changed.emit()
