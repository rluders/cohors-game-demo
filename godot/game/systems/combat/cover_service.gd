class_name CoverService
extends RefCounted
## Low walls (GDD: Cover). They stop part of the damage of shots that come over them, and soldiers look for a place
## behind one. Cohors says how exposed a target is, and finds and reserves the places; what cover means
## for damage, and what makes a place good enough, is decided here.

## Shots leave a unit at this share of its height, and aim at a soldier who ducks.
const MUZZLE := 0.75
const DUCKED := 0.7
## A place protects when at most this share of a soldier can be hit there.
const SHELTERED := 0.5
const LINE_CLEAR := 0
## A soldier walks this many metres further to be fully covered instead of not at all.
const SHELTER_WORTH := 10.0
## What Cohors calls the cells that people can walk on. It knows them as they were before the match, without buildings,
## so it is asked for several places (Cohors issue in the capability map).
const WALKABLE := &"on_foot"
const CANDIDATES := 8

var _world: MatchWorld
var _geometry := CoverBridge.new()
var _walls: Array[Rect2i]


func _init(world: MatchWorld) -> void:
	_world = world
	var map := world.map
	_geometry.configure(map.size.x, map.size.y, 1.0, Vector2.ZERO)
	_walls = map.low_walls
	for wall in _walls:
		for y in range(wall.position.y, wall.end.y):
			for x in range(wall.position.x, wall.end.x):
				_geometry.set_occluder(Vector2i(x, y), map.low_wall_height)
	# Nobody fires through a ridge.
	for ridge in map.ridges:
		for y in range(ridge.position.y, ridge.end.y):
			for x in range(ridge.position.x, ridge.end.x):
				_geometry.set_occluder(Vector2i(x, y), map.ridge_height)
	_geometry.commit()
	var is_bound := _geometry.set_domain_grid(WALKABLE, world.navigation.grid_of(GameIds.GROUND))
	assert(is_bound, "the grids of cover and navigation differ")


## The share of `target` that a shot from `shooter` can hit: 1 in the open, 0 behind a wall.
func exposure(shooter: GameUnit, target: GameUnit) -> float:
	return _exposure_at(shooter, target.ground(), target) if target.data.takes_cover() else 1.0


## What is left of `amount` after the cover of `target`.
func reduce(amount: int, shooter: GameUnit, target: GameUnit) -> int:
	var share := lerpf(_world.catalog.rules.cover_damage_percent / 100.0, 1.0, exposure(shooter, target))
	return maxi(1, roundi(amount * share))


## The best sheltered place that `unit` can walk to and from which it can fire at `enemy`, the nearest of several that are
## equally good; Vector2.INF without one. The place belongs to the unit until release().
func take_place(unit: GameUnit, enemy: GameUnit) -> Vector2:
	release(unit)
	var radius := _world.catalog.rules.cover_search_radius
	if not _walls.any(func(wall: Rect2i) -> bool: return NavigationService.distance_to(wall, unit.ground()) <= radius):
		return Vector2.INF
	var found := _geometry.find_positions({
		"entity": unit.entity_id, "position": unit.ground(), "radius": radius, "domain": WALKABLE, "unit_radius": unit.data.radius,
		"threats": PackedVector2Array([enemy.ground()]), "threat_heights": PackedFloat32Array([_muzzle_of(enemy)]),
		"cover_height": DUCKED, "fire_height": unit.data.height * MUZZLE,
		"target": enemy.ground(), "target_height": _muzzle_of(enemy), "weapon_range": unit.weapon.attack_range,
		"exposure_weight": SHELTER_WORTH, "walk_weight": 1.0, "max_candidates": CANDIDATES,
	})
	for candidate: Dictionary in found["candidates"]:
		if candidate["exposure"] <= SHELTERED and _world.navigation.is_free(unit.data.domain, candidate["position"]):
			_geometry.claim(unit.entity_id, candidate["cell"], DUCKED, unit.data.radius)
			return candidate["position"]
	return Vector2.INF


func release(unit: GameUnit) -> void:
	_geometry.release(unit.entity_id)


## True when `unit` could stand at `place`, sheltered from `enemy`, and fire at it.
func protects(place: Vector2, unit: GameUnit, enemy: GameUnit) -> bool:
	if place.distance_to(enemy.ground()) > unit.weapon.attack_range or _exposure_at(enemy, place, unit) > SHELTERED:
		return false
	if not _world.navigation.is_free(unit.data.domain, place):
		return false
	var line := _world.navigation.line_of_fire.query_batch([Vector3(place.x, unit.global_position.y, place.y)], [enemy.global_position])
	return line[0] == LINE_CLEAR


func _exposure_at(shooter: GameUnit, at: Vector2, target: GameUnit) -> float:
	var result := _geometry.query(shooter.ground(), _muzzle_of(shooter), at, DUCKED, target.data.radius)
	return result["exposure"] if result["status"] == "ok" else 1.0


func _muzzle_of(shooter: GameUnit) -> float:
	return shooter.global_position.y + shooter.data.height * MUZZLE
