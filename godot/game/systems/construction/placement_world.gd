class_name PlacementWorld
extends RefCounted
## The placement adapter of ConstructionBridge: 1 m cells, terrain, and what stands on them.
## Contract: query() changes nothing, try_reserve() takes every covered cell or none, the revision changes
## whenever occupancy does.

const FREE := 0
const OUT_OF_BOUNDS := 1
const BLOCKED := 2

var _map: BattlefieldMap
var _cells := {}
var _areas := {}
var _next_token := 1
var _revision := 0


func _init(map: BattlefieldMap) -> void:
	_map = map


func get_revision() -> int:
	return _revision


func query(outline: PackedVector2Array) -> int:
	return query_area(cells_of(outline))


func query_area(area: Rect2i) -> int:
	if not Rect2i(Vector2i.ZERO, _map.size).encloses(area):
		return OUT_OF_BOUNDS
	for y in range(area.position.y, area.end.y):
		for x in range(area.position.x, area.end.x):
			var cell := Vector2i(x, y)
			if _cells.has(cell) or _map.is_water(cell) or _map.is_ridge(cell):
				return BLOCKED
	return FREE


func try_reserve(outline: PackedVector2Array) -> int:
	var area := cells_of(outline)
	return occupy(area) if query_area(area) == FREE else 0


## Marks `area` as taken without asking (map objects and starting buildings). Returns the token.
func occupy(area: Rect2i) -> int:
	var token := _next_token
	_next_token += 1
	_areas[token] = area
	for y in range(area.position.y, area.end.y):
		for x in range(area.position.x, area.end.x):
			_cells[Vector2i(x, y)] = token
	_revision += 1
	return token


func release(token: int) -> bool:
	if not _areas.has(token):
		return false
	var area: Rect2i = _areas[token]
	_areas.erase(token)
	for y in range(area.position.y, area.end.y):
		for x in range(area.position.x, area.end.x):
			_cells.erase(Vector2i(x, y))
	_revision += 1
	return true


func is_reserved(token: int) -> bool:
	return _areas.has(token)


## True when something reserved lies inside `area` (terrain does not count).
func has_occupant(area: Rect2i) -> bool:
	return _areas.values().any(func(taken: Rect2i) -> bool: return taken.intersects(area))


## The cells an axis-aligned outline covers.
static func cells_of(outline: PackedVector2Array) -> Rect2i:
	var bounds := Rect2(outline[0], Vector2.ZERO)
	for point in outline:
		bounds = bounds.expand(point)
	var start := Vector2i(bounds.position.round())
	return Rect2i(start, Vector2i(bounds.end.round()) - start)
