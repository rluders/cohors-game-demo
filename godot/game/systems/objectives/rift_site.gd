class_name RiftSite
extends BaseEntity
## The central control point (GDD: Rift Site): capture by presence, and an Aether grant for its owner.

signal captured(team: int)
signal lost(team: int)

const POINT := 1
const CONTESTED := 2

var _world: MatchWorld
var _points := ControlPointsBridge.new()
var _service: OwnershipService
var _tick := 0
var _ring: MeshInstance3D


static func create(world: MatchWorld) -> RiftSite:
	var site := RiftSite.new()
	site._world = world
	site.name = "RiftSite"
	site.team = GameIds.NEUTRAL
	site.sight_range = 0
	site.position = Vector3(world.map.rift_site.x, 0, world.map.rift_site.y)
	site._build_visual()
	return site


## Call once the site is in the tree and registered.
func start() -> void:
	var rules := _world.catalog.rules
	_service = OwnershipService.new(_world.registry)
	_points.configure(_service)
	var added: bool = _points.add_point(POINT, {
		"capture_threshold": rules.rift_capture_threshold, "capture_rate": rules.rift_capture_rate,
		"neutralize_rate": rules.rift_neutralize_rate, "decay_rate": rules.rift_decay_rate,
		"min_presence": rules.rift_min_presence, "rate_per_extra_unit": rules.rift_rate_per_extra_unit,
		"max_counted_units": rules.rift_max_counted_units, "radius": rules.rift_radius,
	}, _world.map.rift_site, entity_id)
	assert(added, "the Rift Site could not be registered")


func tick(units: Array[GameUnit]) -> void:
	_tick += 1
	_service.tick = _tick
	var ids := PackedInt32Array()
	var entities := PackedInt64Array()
	var teams := PackedInt32Array()
	for unit in units:
		if unit.data.domain == GameIds.GROUND and not unit.data.is_worker() \
				and unit.ground().distance_to(_world.map.rift_site) <= _world.catalog.rules.rift_radius:
			ids.append(POINT)
			entities.append(unit.entity_id)
			teams.append(unit.team)
	_points.evaluate(_tick, ids, entities, teams)
	for event: Dictionary in _points.drain_events():
		match event["type"]:
			"captured":
				captured.emit(event["team"])
			"neutralized":
				lost.emit(event["previous_owner"])
	var rules := _world.catalog.rules
	if holder() != GameIds.NEUTRAL and _tick % (rules.rift_grant_seconds * GameIds.TICKS_PER_SECOND) == 0:
		_world.ledger.deposit(holder(), GameIds.AETHER, rules.rift_grant_amount)
	_show_state()


## The team that holds the site, or GameIds.NEUTRAL.
func holder() -> int:
	return _points.get_owner(POINT)


func is_contested() -> bool:
	return _points.get_state(POINT) == CONTESTED


## Capture progress 0..1 of capturing_team().
func capture_progress() -> float:
	return float(_points.get_progress(POINT)) / _world.catalog.rules.rift_capture_threshold


func capturing_team() -> int:
	return _points.get_capturer(POINT)


func _build_visual() -> void:
	# Only the 2 x 2 m core blocks movement; everything beyond it is flat or above the units.
	var stone := VisualRegistry.surface(&"ancient", 4.0)
	var floor_mesh := CylinderMesh.new()
	floor_mesh.top_radius = _world.catalog.rules.rift_radius - 0.6
	floor_mesh.bottom_radius = floor_mesh.top_radius + 0.2
	floor_mesh.height = 0.06
	floor_mesh.radial_segments = 48
	_add_part(floor_mesh, stone).position.y = 0.03
	for radius: float in [2.6, 5.2]:
		var inlay := TorusMesh.new()
		inlay.inner_radius = radius
		inlay.outer_radius = radius + 0.16
		inlay.rings = 48
		var part := _add_part(inlay, VisualRegistry.aether())
		part.position.y = 0.06
		part.scale.y = 0.2
	for i in 3:
		_add_part(RockShapes.arch(3.4, 7.0, 0.85), stone).rotation.y = TAU * i / 3.0 + 0.5
	for i in 5:
		var angle := i * 1.5
		var height := 5.0 if i == 0 else 1.8 + 0.4 * i
		var crystal := _add_part(RockShapes.crystal(height * 0.13, height), VisualRegistry.aether())
		crystal.position = Vector3.ZERO if i == 0 else Vector3(cos(angle), 0, sin(angle)) * 0.6
		crystal.rotation = Vector3.ZERO if i == 0 else Vector3(sin(angle), 0, -cos(angle)) * 0.35
	var light := OmniLight3D.new()
	light.light_color = Color("5fe3f5")
	light.light_energy = 3.0
	light.omni_range = 11.0
	light.position.y = 3.0
	add_child(light)
	var ring := TorusMesh.new()
	ring.outer_radius = _world.catalog.rules.rift_radius
	ring.inner_radius = ring.outer_radius - 0.35
	_ring = MeshInstance3D.new()
	_ring.mesh = ring
	_ring.position.y = 0.05
	_ring.scale.y = 0.3
	add_child(_ring)


func _add_part(mesh: Mesh, material: Material) -> MeshInstance3D:
	var part := MeshInstance3D.new()
	part.mesh = mesh
	part.material_override = material
	add_child(part)
	return part


func _show_state() -> void:
	var shown := holder() if holder() != GameIds.NEUTRAL else capturing_team()
	var color := _world.team_color(shown) if shown != GameIds.NEUTRAL else VisualRegistry.NEUTRAL_COLOR
	if is_contested() and _tick % GameIds.TICKS_PER_SECOND < GameIds.TICKS_PER_SECOND / 2:
		color = Color.WHITE
	_ring.material_override = VisualRegistry.material(color)
