class_name NavigationService
extends Node
## One Cohors grid backend per movement domain, built from the MapDefinition, plus the direct-fire geometry.
## Only the ground grid changes during a match (buildings and resource nodes).

const CHUNK := 8
const DIRECTIONS := 16

var domains: DomainNavigation
var line_of_fire := LineOfFireBridge.new()
var _map: MapDefinition
var _grids := {}


func setup(map: MapDefinition) -> void:
	_map = map
	var registry := MovementDomainRegistry.new()
	registry.register(MovementDomain.make(GameIds.WATER, 3))
	registry.register(MovementDomain.make(GameIds.AIR, 3))
	domains = DomainNavigation.new(registry)
	for domain in [GameIds.GROUND, GameIds.WATER, GameIds.AIR]:
		var reason := domains.bind_backend(domain, _create_backend(domain))
		assert(reason == DomainNavigation.Reason.OK, "cannot bind %s: %s" % [domain, DomainNavigation.describe(reason)])
	line_of_fire.configure(map.size.x, map.size.y, Vector2.ZERO, 1.0)
	for area in map.ridges:
		for y in range(area.position.y, area.end.y):
			for x in range(area.position.x, area.end.x):
				line_of_fire.set_occluder(x, y, map.ridge_height)
	line_of_fire.commit()


## Blocks or frees cells for ground units.
func set_ground_blocked(cells: Rect2i, blocked: bool) -> void:
	if blocked:
		_grids[GameIds.GROUND].set_cells_blocked(cells, true)
	else:
		_grids[GameIds.GROUND].clear_cells(cells)


func is_free(domain: StringName, point: Vector2) -> bool:
	return _map.bounds().has_point(point) and not _grids[domain].is_blocked(Vector2i(point.floor()))


## True when a body of `radius` fits at `point`.
func fits(domain: StringName, point: Vector2, radius: float) -> bool:
	if not is_free(domain, point):
		return false
	for corner in [Vector2(1, 1), Vector2(1, -1), Vector2(-1, 1), Vector2(-1, -1)]:
		if not is_free(domain, point + corner * radius * 0.7):
			return false
	return true


## The free point nearest to `point`, searched outward up to `reach` metres; Vector2.INF when there is none.
func nearest_free(domain: StringName, point: Vector2, reach := 40.0) -> Vector2:
	if is_free(domain, point):
		return point
	var distance := 1.0
	while distance <= reach:
		for i in DIRECTIONS:
			var candidate := point + Vector2.from_angle(TAU * i / DIRECTIONS) * distance
			if is_free(domain, candidate):
				return candidate
		distance += 1.0
	return Vector2.INF


## Where a unit coming from `from` should stand to touch the footprint `area`: the free point on the ring
## `gap` metres around it that is nearest to `from`; Vector2.INF when the footprint is enclosed.
func approach(domain: StringName, from: Vector2, area: Rect2, gap: float) -> Vector2:
	var ring := area.grow(gap)
	var direct := edge_point(ring, from)
	if is_free(domain, direct):
		return direct
	var best := Vector2.INF
	var perimeter := 2.0 * (ring.size.x + ring.size.y)
	for i in ceili(perimeter):
		var candidate := _point_on(ring, i)
		if is_free(domain, candidate) and from.distance_squared_to(candidate) < from.distance_squared_to(best):
			best = candidate
	return best


## The point of the border of `area` nearest to `from` (or `from` clamped into it when it is outside).
static func edge_point(area: Rect2, from: Vector2) -> Vector2:
	return from.clamp(area.position, area.end)


static func distance_to(area: Rect2, from: Vector2) -> float:
	return from.distance_to(edge_point(area, from))


## True when nothing opaque is on the straight line between two positions.
func has_line_of_fire(from: Vector3, to: Vector3) -> bool:
	return line_of_fire.query_batch(PackedVector3Array([from]), PackedVector3Array([to]))[0] == 0


func _point_on(area: Rect2, distance: float) -> Vector2:
	if distance < area.size.x:
		return area.position + Vector2(distance, 0)
	distance -= area.size.x
	if distance < area.size.y:
		return Vector2(area.end.x, area.position.y + distance)
	distance -= area.size.y
	if distance < area.size.x:
		return Vector2(area.end.x - distance, area.end.y)
	return Vector2(area.position.x, area.end.y - (distance - area.size.x))


func _create_backend(domain: StringName) -> Node:
	var count := _map.size.x * _map.size.y
	var cost := PackedInt32Array()
	cost.resize(count)
	cost.fill(100)
	var elevation := PackedFloat32Array()
	elevation.resize(count)
	var blocked := PackedByteArray()
	blocked.resize(count)
	match domain:
		GameIds.GROUND:
			_fill(blocked, _map.water, 1)
			_fill(blocked, _map.ridges, 1)
		GameIds.WATER:
			blocked.fill(1)
			_fill(blocked, _map.water, 0)
	var resource := NavigationGridResource.new()
	var error: String = resource.set_cells(_map.size.x, _map.size.y, 1.0, CHUNK, Vector2.ZERO, cost, elevation, blocked)
	assert(error.is_empty(), error)
	var runtime := NavigationGridRuntime.new()
	runtime.name = "%sGrid" % domain.capitalize()
	runtime.Grid = resource
	add_child(runtime)
	_grids[domain] = runtime
	var backend := GridNavigationBackend.new()
	backend.name = "%sBackend" % domain.capitalize()
	backend.Runtime = runtime
	add_child(backend)
	var profile := NavigationProfile.new()
	profile.domain = domain
	profile.dimension = 3
	backend.prepare(profile, RID())
	return backend


func _fill(cells: PackedByteArray, areas: Array[Rect2i], value: int) -> void:
	for area in areas:
		for y in range(area.position.y, area.end.y):
			for x in range(area.position.x, area.end.x):
				cells[y * _map.size.x + x] = value
