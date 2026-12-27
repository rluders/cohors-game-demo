class_name MatchConsole
extends DevConsoleOverlay
## The Cohors developer console over a match (docs: How It Works): F3 opens it, `help` lists the commands. Cohors brings the
## commands for its modules; this class tells them where things are in this game, and adds `win` and `opponent`.
## Release exports have no console.

## How far from the mouse `kill` and `damage` look for a target, in metres.
const REACH := 3.0

var _world: MatchWorld
var _camera_rig: IsoCameraRig


## The speed and the pause of the match, for `speed`, `pause` and `step`.
class Clock:
	## Faster than this, a frame has no time for all the ticks it needs.
	const LARGEST_SPEED := 8.0

	var _world: MatchWorld


	func _init(world: MatchWorld) -> void:
		_world = world


	func set_time_scale(factor: float) -> void:
		Engine.time_scale = minf(factor, LARGEST_SPEED)


	func get_time_scale() -> float:
		return Engine.time_scale


	func set_paused(value: bool) -> void:
		_world.set_physics_process(not value)


	func is_paused() -> bool:
		return not _world.is_physics_processing()


	func advance_ticks(count: int) -> void:
		for i in count:
			if not _world.is_over:
				_world.step()


func _init() -> void:
	# The default, the key left of the 1, is not the same key on every keyboard layout.
	toggle_key = KEY_F3


func _ready() -> void:
	super()
	if not available:
		return
	# Cohors makes the log too low for its font, and then the newest lines are the ones that do not fit.
	var output: Label = get_node("DevConsole").find_children("*", "Label", true, false)[0]
	var line := output.get_line_height() + output.get_theme_constant(&"line_spacing")
	output.custom_minimum_size.y = visible_lines * line


func _exit_tree() -> void:
	Engine.time_scale = 1.0


func setup(world: MatchWorld, selection: SelectionManager, camera_rig: IsoCameraRig) -> void:
	_world = world
	_camera_rig = camera_rig
	console.print_to_output = false
	# The controls, the HUD and the camera belong to one player, so the console cannot change sides.
	console.unregister(&"team")
	DevConsoleCommands.register_economy(console, world.ledger.economy, PackedStringArray(GameIds.RESOURCES))
	DevConsoleCommands.register_population(console, world.ledger.population)
	DevConsoleCommands.register_spawn(console, _units(), _spawn, _cursor)
	DevConsoleCommands.register_combat(console, _targets.bind(selection), world.registry.resolve)
	DevConsoleCommands.register_vision(console, world.vision)
	DevConsoleCommands.register_time(console, Clock.new(world))
	DevConsoleCommands.register_finish(console, _selected_producers.bind(selection), world.construction.bridge, _selected_sites.bind(selection))
	console.register(&"win", _win, "win [team]", "Ends the match: the other side gives up.")
	console.register(&"opponent", _opponent, "opponent on|off", "Lets the computer player act, or stops it.", [PackedStringArray(["on", "off"])])
	# The camera reads the keys directly, so it would move while someone types.
	toggled.connect(func(is_shown: bool) -> void: _camera_rig.set_process(not is_shown))


# The units of the design, as the catalog that `spawn` reads.
func _units() -> Catalog:
	var catalog := Catalog.new()
	for unit in _world.catalog.units():
		var entry := CatalogEntry.new()
		entry.id = unit.id
		entry.display_name = unit.display_name
		catalog.entries.append(entry)
	return catalog


func _spawn(entry: CatalogEntry, team: int, at: Vector2) -> GameUnit:
	var data := _world.catalog.unit(entry.id)
	var place := _world.navigation.nearest_free(data.domain, at)
	return _world.spawn_unit(data, team, place) if GameIds.TEAMS.has(team) and place.is_finite() else null


# Where the mouse points on the ground.
func _cursor() -> Vector2:
	var mouse := get_viewport().get_mouse_position()
	var camera := _camera_rig.camera
	var hit: Variant = Plane(Vector3.UP, 0).intersects_ray(camera.project_ray_origin(mouse), camera.project_ray_normal(mouse))
	if hit == null or not _world.map.bounds().has_point(Vector2(hit.x, hit.z)):
		return Vector2.INF
	return Vector2(hit.x, hit.z)


# What `kill` and `damage` hit: the selection, or without one the nearest unit or building at the mouse. Only that way
# can they reach an enemy, which nobody can select.
func _targets(selection: SelectionManager) -> Array[int]:
	var ids := selection.get_selected_ids()
	var at := _cursor()
	if not ids.is_empty() or not at.is_finite():
		return ids
	var best: BaseEntity
	var best_distance := REACH
	for unit in _world.units:
		if unit.ground().distance_to(at) < best_distance:
			best = unit
			best_distance = unit.ground().distance_to(at)
	for building in _world.buildings:
		var distance := NavigationService.distance_to(building.footprint(), at)
		if distance < best_distance:
			best = building
			best_distance = distance
	if best != null:
		ids.append(best.entity_id)
	return ids


func _selected_buildings(selection: SelectionManager) -> Array[GameBuilding]:
	var buildings: Array[GameBuilding] = []
	for id in selection.get_selected_ids():
		var building := _world.registry.resolve(id) as GameBuilding
		if building != null:
			buildings.append(building)
	return buildings


func _selected_producers(selection: SelectionManager) -> Array:
	return _selected_buildings(selection).filter(func(b: GameBuilding) -> bool: return b.is_completed and b.production != null) \
		.map(func(b: GameBuilding) -> ProductionComponent: return b.production)


func _selected_sites(selection: SelectionManager) -> Array:
	return _selected_buildings(selection).filter(func(b: GameBuilding) -> bool: return not b.is_completed).map(_world.construction.site_of)


func _win(arguments: PackedStringArray) -> Variant:
	var team: Variant = console.team_arg(arguments, 0)
	if team == null or not GameIds.TEAMS.has(team):
		return DevConsole.fail("usage: win [0|1]")
	_world.surrender(GameIds.ENEMY if team == GameIds.PLAYER else GameIds.PLAYER)
	return "team %d wins" % team


func _opponent(arguments: PackedStringArray) -> Variant:
	if arguments.is_empty() or not arguments[0] in ["on", "off"]:
		return DevConsole.fail("usage: opponent on|off")
	_world.commanders_enabled = arguments[0] == "on"
	return "opponent %s" % arguments[0]
