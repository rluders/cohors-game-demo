class_name MemoryService
extends RefCounted
## What each team remembers (GDD: Vision, Memory): where it last saw an enemy, and where it lost its own. Cohors keeps
## both and only ever learns what the team sees; VisionManager feeds it. The minimap draws the sightings.

## Kind of what is no soldier. A soldier has the column of its armor class in the damage matrix plus one.
const NO_SOLDIER := 0
const INTERVAL := 3
const DANGER_CELL := 4.0

var _world: MatchWorld
var _teams := TeamMemoryBridge.new()


func _init(world: MatchWorld) -> void:
	_world = world
	var rules := world.catalog.rules
	var per_second := float(GameIds.TICKS_PER_SECOND) / MatchWorld.VISION_TICKS
	var cells := Vector2i((Vector2(world.map.size) / DANGER_CELL).ceil())
	var ok := _teams.configure(GameIds.TEAMS.size(), cells, DANGER_CELL, Vector2.ZERO, INTERVAL, roundi(rules.memory_seconds * per_second),
		1.0 / (rules.danger_seconds * per_second))
	assert(ok, "cannot configure the memory")
	world.vision.team_memory = _teams


## The kind that a sighting of `data` carries.
func kind_of(data: UnitData) -> int:
	return NO_SOLDIER if data.is_worker() else 1 + _world.catalog.damage_matrix.ArmorClasses.find(String(data.armor_class))


## The armor class of every enemy soldier `team` remembers.
func armor_of_enemies(team: int) -> Array[StringName]:
	var found: Array[StringName] = []
	for sighting: Dictionary in _teams.get_sightings(team):
		if sighting["kind"] != NO_SOLDIER:
			found.append(StringName(_world.catalog.damage_matrix.ArmorClasses[sighting["kind"] - 1]))
	return found


func remembers(team: int, entity: BaseEntity) -> bool:
	return _teams.has_sighting(team, entity.entity_id)


## About how many `team` has lately lost around `point`.
func danger(team: int, point: Vector2) -> float:
	return _teams.get_danger(team, point)


## Whoever sees it die forgets it; its own team remembers the place. Everyone else keeps believing in it.
func report_death(entity: BaseEntity) -> void:
	var at := Vector2(entity.global_position.x, entity.global_position.z)
	_teams.report_death(entity.entity_id, at, _world.vision.get_vision_grid())
	if entity is GameUnit:
		_teams.add_danger(entity.team, at, 1.0, _world.catalog.rules.danger_radius)


## For what leaves the match without dying.
func forget(id: int) -> void:
	for team in GameIds.TEAMS:
		_teams.forget(team, id)
