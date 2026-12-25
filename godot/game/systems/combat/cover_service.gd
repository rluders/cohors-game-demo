class_name CoverService
extends RefCounted
## Low walls (GDD: Cover). They stop part of the damage of shots that come over them, and soldiers look for a place
## behind one. Cohors says how exposed a target is; what that means for damage and who goes where is decided here.

## Shots leave a unit at this share of its height, and aim at a soldier who ducks.
const MUZZLE := 0.75
const DUCKED := 0.7
## A place protects when at most this share of a soldier can be hit there.
const SHELTERED := 0.5
const LINE_CLEAR := 0

var _world: MatchWorld
var _geometry := CoverBridge.new()
var _places := PackedVector2Array()
# The unit that has each taken place, by the index of the place.
var _taken := {}


func _init(world: MatchWorld) -> void:
	_world = world
	var map := world.map
	_geometry.configure(map.size.x, map.size.y, 1.0, Vector2.ZERO)
	for wall in map.low_walls:
		for y in range(wall.position.y, wall.end.y):
			for x in range(wall.position.x, wall.end.x):
				_geometry.set_occluder(Vector2i(x, y), map.low_wall_height)
		_add_places(wall)
	_geometry.commit()


## The share of `target` that a shot from `shooter` can hit: 1 in the open, 0 behind a wall.
func exposure(shooter: GameUnit, target: GameUnit) -> float:
	return _exposure_at(shooter, target.ground(), target) if target.data.takes_cover() else 1.0


## What is left of `amount` after the cover of `target`.
func reduce(amount: int, shooter: GameUnit, target: GameUnit) -> int:
	var share := lerpf(_world.catalog.rules.cover_damage_percent / 100.0, 1.0, exposure(shooter, target))
	return maxi(1, roundi(amount * share))


## The nearest free place near `unit` that protects it from `enemy` and lets it fire at it; Vector2.INF without one.
## The place belongs to the unit until release().
func take_place(unit: GameUnit, enemy: GameUnit) -> Vector2:
	release(unit)
	var best := -1
	var best_distance := _world.catalog.rules.cover_search_radius
	for i in _places.size():
		var distance := _places[i].distance_to(unit.ground())
		if distance < best_distance and not _taken.has(i) and protects(_places[i], unit, enemy):
			best = i
			best_distance = distance
	if best < 0:
		return Vector2.INF
	_taken[best] = unit.entity_id
	return _places[best]


func release(unit: GameUnit) -> void:
	var place: Variant = _taken.find_key(unit.entity_id)
	if place != null:
		_taken.erase(place)


## True when `unit` could stand at `place`, sheltered from `enemy`, and fire at it.
func protects(place: Vector2, unit: GameUnit, enemy: GameUnit) -> bool:
	if place.distance_to(enemy.ground()) > unit.weapon.attack_range or _exposure_at(enemy, place, unit) > SHELTERED:
		return false
	if not _world.navigation.is_free(unit.data.domain, place):
		return false
	var line := _world.navigation.line_of_fire.query_batch([Vector3(place.x, unit.global_position.y, place.y)], [enemy.global_position])
	return line[0] == LINE_CLEAR


func _exposure_at(shooter: GameUnit, at: Vector2, target: GameUnit) -> float:
	var muzzle := shooter.global_position.y + shooter.data.height * MUZZLE
	var result := _geometry.query(shooter.ground(), muzzle, at, DUCKED, target.data.radius)
	return result["exposure"] if result["status"] == "ok" else 1.0


# One place per metre along both long sides.
func _add_places(wall: Rect2i) -> void:
	var is_upright := wall.size.y > wall.size.x
	for i in maxi(wall.size.x, wall.size.y):
		for side: float in [-0.6, (wall.size.x if is_upright else wall.size.y) + 0.6]:
			_places.append(Vector2(wall.position) + (Vector2(side, i + 0.5) if is_upright else Vector2(i + 0.5, side)))
