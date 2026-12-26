class_name MemoryService
extends RefCounted
## What each team remembers (GDD: Vision, Memory): where it last saw an enemy, and where it lost its own. Cohors keeps
## both and only ever learns what the team sees; VisionManager feeds it. The minimap draws the sightings.

const INTERVAL := 3
const DANGER_CELL := 4.0

var _world: MatchWorld
# What a team recognizes a unit by: its place in this list is the kind that a sighting carries.
var _types: Array[UnitData]
var _teams := TeamMemoryBridge.new()


func _init(world: MatchWorld) -> void:
	_world = world
	_types = world.catalog.units()
	var rules := world.catalog.rules
	var per_second := float(GameIds.TICKS_PER_SECOND) / MatchWorld.VISION_TICKS
	var cells := Vector2i((Vector2(world.map.size) / DANGER_CELL).ceil())
	var ok := _teams.configure(GameIds.TEAMS.size(), cells, DANGER_CELL, Vector2.ZERO, INTERVAL, roundi(rules.memory_seconds * per_second),
		1.0 / (rules.danger_seconds * per_second))
	assert(ok, "cannot configure the memory")
	world.vision.team_memory = _teams


## The kind that a sighting of `data` carries.
func kind_of(data: UnitData) -> int:
	return _types.find(data)


## The type of every enemy unit `team` remembers, workers left out.
func soldiers_of_enemies(team: int) -> Array[UnitData]:
	var found: Array[UnitData] = []
	for sighting: Dictionary in _teams.get_sightings(team):
		var data := _types[sighting["kind"]]
		if not data.is_worker():
			found.append(data)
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
	# A soldier was reported when it went down.
	if entity is GameUnit and entity.downed == null:
		report_loss(entity)


## The team of `unit` remembers that this place cost it a unit.
func report_loss(unit: GameUnit) -> void:
	_teams.add_danger(unit.team, unit.ground(), 1.0, _world.catalog.rules.danger_radius)


## For what leaves the match without dying.
func forget(id: int) -> void:
	for team in GameIds.TEAMS:
		_teams.forget(team, id)
