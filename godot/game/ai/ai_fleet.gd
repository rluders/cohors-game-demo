class_name AiFleet
extends RefCounted
## Ships and aircraft of the computer player (GDD: AI Opponent). They support its army on the ground: aircraft that hit the
## ground raid the enemy's workers, fighters are only bought against aircraft it knows of, and ships guard the outer deposit.

## Raiders leave together, and the next raid starts this long after the last one.
const RAID_SECONDS := 60
## A raid ends when more enemies than this for each raider can shoot back.
const RAID_COURAGE := 1.0
const RAID_SIGHT := 14.0
## Raiders fly around the armies, this far from the edge of the map.
const EDGE := 10.0
const NEAR := 6.0

var _world: MatchWorld
var _team: int
var _enemy: int
var _level: AiLevel
var _raid: Array[GameUnit] = []
var _next_raid := 0


func _init(world: MatchWorld, team: int, level: AiLevel) -> void:
	_world = world
	_team = team
	_enemy = GameIds.ENEMY if team == GameIds.PLAYER else GameIds.PLAYER
	_level = level


## Whether another `data`, a ship or an aircraft, is worth its price now.
func wants(data: UnitData) -> bool:
	var army := _own(GameIds.GROUND)
	if army.size() < _level.supported_army or army.filter(_is_heavy).size() < _level.supported_heavies:
		return false
	var owned := _world.units.filter(func(u: GameUnit) -> bool: return u.team == _team and u.data == data).size()
	if data.domain == GameIds.WATER:
		return owned < _level.ships and _outpost() != null
	if data.can_hit(GameIds.GROUND):
		return owned < _level.raiders
	return owned < mini(_level.raiders, _world.memory.soldiers_of_enemies(_team).filter(func(e: UnitData) -> bool:
		return e.domain == GameIds.AIR).size())


## The building that produces what it wants and has no place to come from, or null.
func next_building() -> BuildingData:
	for data in _world.catalog.units_of(_world.factions[_team]):
		if data.domain == GameIds.GROUND or not wants(data):
			continue
		var producer := _world.catalog.producer_of(data.id)
		if _world.has_completed(_team, producer.requires) and not _world.has_completed(_team, producer.id) \
				and (producer.site != BuildingData.Site.COASTAL or _world.construction.is_free_coast(coast_for(producer))):
			return producer
	return null


## The coastal site on the shore of the outpost and on its own side.
func coast_for(data: BuildingData) -> Vector2:
	var outpost := _outpost()
	return _world.construction.snap(data, Vector2(_world.map.starts[_team].x, outpost.ground().y if outpost != null else 0.0))


func think(tick: int) -> void:
	var aircraft := _own(GameIds.AIR)
	_run_raid(aircraft.filter(func(u: GameUnit) -> bool: return u.data.can_hit(GameIds.GROUND)), tick)
	_run_fighters(aircraft.filter(func(u: GameUnit) -> bool: return not u.data.can_hit(GameIds.GROUND)))
	var outpost := _outpost()
	if outpost != null:
		var station := _world.navigation.nearest_free(GameIds.WATER, outpost.ground())
		for ship in _own(GameIds.WATER):
			if ship.brain.is_idle() and ship.ground().distance_to(station) > NEAR:
				ship.brain.give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, station))


func _run_raid(raiders: Array[GameUnit], tick: int) -> void:
	_raid.assign(_raid.filter(func(u: Variant) -> bool: return is_instance_valid(u) and u.is_alive() and not u.brain.is_idle()))
	if not _raid.is_empty():
		_next_raid = tick + RAID_SECONDS * GameIds.TICKS_PER_SECOND
		if _defenders_near(_raid[0]) > _raid.size() * RAID_COURAGE:
			for unit in _raid:
				unit.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, _home()))
			_raid.clear()
		return
	if tick < _next_raid or raiders.size() < _level.raiders:
		return
	var target := _raid_target()
	if target == null:
		return
	var is_north := target.ground().y < _world.map.size.y / 2.0
	var edge := EDGE if is_north else _world.map.size.y - EDGE
	for unit in raiders:
		unit.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, Vector2(_home().x, edge)))
		unit.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, Vector2(target.ground().x, edge)), true)
		unit.brain.give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, target.ground()), true)
		unit.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, Vector2(target.ground().x, edge)), true)
		unit.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, Vector2(_home().x, edge)), true)
		unit.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, _home()), true)
	_raid.assign(raiders)


# Fighters attack the aircraft their team sees and otherwise stay with the workers, where a raid would come.
func _run_fighters(fighters: Array[GameUnit]) -> void:
	var target: GameUnit
	for unit in _world.units:
		if unit.team == _enemy and unit.data.domain == GameIds.AIR and _world.is_visible_to(_team, unit) \
				and (target == null or unit.ground().distance_to(_home()) < target.ground().distance_to(_home())):
			target = unit
	for fighter in fighters:
		if fighter.brain.is_idle() and fighter.weapon.get_acquired_target() == null:
			if target != null:
				fighter.brain.give(UnitOrder.on_target(UnitOrder.Type.ATTACK, target))
			elif fighter.ground().distance_to(_home()) > NEAR:
				fighter.brain.give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, _home()))


# Where the enemy's workers probably are: the Materials on its side of the map where the team has lately lost the least.
func _raid_target() -> ResourceNode:
	var best: ResourceNode
	var start := _world.map.starts[_enemy]
	for node in _world.resource_nodes:
		if node.type != GameIds.MATERIALS or node.ground().distance_to(start) >= node.ground().distance_to(_world.map.starts[_team]):
			continue
		if best == null or _reluctance(node) < _reluctance(best):
			best = node
	return best


# A loss at a deposit weighs as much as a long way from the enemy base.
func _reluctance(node: ResourceNode) -> float:
	return _world.memory.danger(_team, node.ground()) * 100.0 + node.ground().distance_to(_world.map.starts[_enemy])


func _defenders_near(raider: GameUnit) -> int:
	return _world.units.filter(func(u: GameUnit) -> bool:
		return u.team == _enemy and not u.data.is_worker() and u.data.can_hit(GameIds.AIR) \
			and u.ground().distance_to(raider.ground()) <= RAID_SIGHT and _world.is_visible_to(_team, u)).size()


# From a structure that costs Aether: what wins its fights on the ground comes first.
func _is_heavy(unit: GameUnit) -> bool:
	return _world.catalog.producer_of(unit.data.id).cost_aether > 0


# The drop-off that the team has built furthest from its base; null while all are at home.
func _outpost() -> GameBuilding:
	var start := _world.map.starts[_team]
	var best: GameBuilding
	for building in _world.buildings:
		if building.team == _team and building.data.is_drop_off and building.is_completed and building.ground().distance_to(start) > AiCommander.DEFENSE_RADIUS \
				and (best == null or building.ground().distance_to(start) > best.ground().distance_to(start)):
			best = building
	return best


func _home() -> Vector2:
	var headquarters := _world.headquarters_of(_team)
	return headquarters.ground() if headquarters != null else _world.map.starts[_team]


func _own(domain: StringName) -> Array[GameUnit]:
	return _world.units.filter(func(u: GameUnit) -> bool: return u.team == _team and not u.data.is_worker() and u.data.domain == domain)
