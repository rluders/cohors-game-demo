class_name MatchWorld
extends Node3D
## One running match: owns the entities, builds the services and steps them in a fixed order, 30 times a second.
## Nothing here knows about the HUD; the interface listens to these signals and calls these services.

signal unit_spawned(unit: GameUnit)
signal unit_died(unit: GameUnit)
signal building_completed(building: GameBuilding)
signal building_destroyed(building: GameBuilding)
signal entity_attacked(entity: BaseEntity)
signal match_ended(winner: int)

const HEADQUARTERS_TAG := "hq"
## Sight is recomputed this often, in ticks.
const VISION_TICKS := 3
## Value of the Cohors enum OcclusionState, which GDScript cannot name.
const OCCLUDER := 2

@export var registry: EntityRegistry
@export var movement: MovementSystem
@export var vision: VisionManager
@export var entities_root: Node3D

var catalog: ContentCatalog
var map: MapDefinition
var factions := {}
var units: Array[GameUnit] = []
var buildings: Array[GameBuilding] = []
var resource_nodes: Array[ResourceNode] = []

var navigation: NavigationService
var placement: PlacementWorld
var ledger: TeamLedger
var combat: CombatService
var harvest: HarvestService
var abilities: AbilityService
var construction: ConstructionService
var production: ProductionService
var rift_site: RiftSite
var commanders: Array[AiCommander] = []
var map_view: MapView
var is_over := false
## Cohors E-04 events: damage and destruction of every entity.
var combat_events := EventChannel.new()

var _rules := MatchRulesBridge.new()
var _tick := 0
var _started := false


## Builds the world and starts the match. `team_factions` maps each team id to its faction.
func start(definition: MapDefinition, team_factions: Dictionary, ai_teams: Array[int]) -> void:
	map = definition
	factions = team_factions
	catalog = ContentCatalog.load_default()
	map_view = MapView.new()
	map_view.name = "MapView"
	add_child(map_view)
	map_view.build(map)
	navigation = NavigationService.new()
	navigation.name = "Navigation"
	add_child(navigation)
	navigation.setup(map)
	movement.auto_step = false
	movement.domain_navigation = navigation.domains
	_configure_vision()
	placement = PlacementWorld.new(map)
	ledger = TeamLedger.new(catalog.rules.supply_cap)
	combat = CombatService.new()
	combat.name = "Combat"
	add_child(combat)
	combat.setup(self)
	combat_events.domain = &"combat"
	combat_events.warn_without_listeners = false
	abilities = AbilityService.new(self)
	abilities.effect_changed.connect(func(unit: GameUnit, effect: EffectData) -> void: unit.show_effect(effect))
	harvest = HarvestService.new(self)
	construction = ConstructionService.new(self)
	production = ProductionService.new(self)
	ledger.economy.resource_depleted.connect(_on_node_depleted)
	_place_map_objects()
	for team in GameIds.TEAMS:
		_place_team(team)
	for team in ai_teams:
		commanders.append(AiCommander.new(self, team))
	_started = true


func _physics_process(_delta: float) -> void:
	if _started and not is_over:
		step()


## One simulation tick. The order is part of the design: sight, orders, abilities, movement, combat, work,
## objectives, result. Everything that has a clock is advanced from here, so a match plays the same at any frame rate.
func step() -> void:
	_tick += 1
	if _tick % VISION_TICKS == 1:
		vision.step_backend()
	for commander in commanders:
		commander.tick()
	for unit in units.duplicate():
		if unit.is_alive():
			unit.brain.tick()
	abilities.tick()
	movement.step(1.0 / GameIds.TICKS_PER_SECOND)
	combat.tick(units, buildings)
	harvest.tick()
	construction.tick()
	production.tick(buildings)
	rift_site.tick(units)
	_check_result()


func spawn_unit(data: UnitData, team: int, at: Vector2) -> GameUnit:
	var unit: GameUnit = load(data.scene_path()).instantiate()
	unit.setup(team, at, self)
	entities_root.add_child(unit)
	units.append(unit)
	ledger.population.add(unit.entity_id, team, 0, data.supply)
	abilities.open(unit)
	unit.died.connect(_on_unit_died)
	unit.health.on_damage.connect(func(_amount: int) -> void: entity_attacked.emit(unit))
	unit_spawned.emit(unit)
	return unit


## Adds a building as an unfinished site. Use ConstructionService.place() for one that is paid and built.
func spawn_building(data: BuildingData, team: int, center: Vector2) -> GameBuilding:
	var building: GameBuilding = load(data.scene_path()).instantiate()
	building.setup(team, center, self)
	entities_root.add_child(building)
	buildings.append(building)
	map_view.clear(building.footprint())
	building.destroyed.connect(_on_building_destroyed)
	return building


## Turns a finished site into a working building.
func complete_building(building: GameBuilding) -> void:
	building.complete()
	var data := building.data
	if data.storage > 0:
		ledger.add_capacity(building.team, data.storage)
	if data.supply > 0:
		ledger.population.add(building.entity_id, building.team, data.supply, 0)
	production.open(building)
	building.health.on_damage.connect(func(_amount: int) -> void: entity_attacked.emit(building))
	building_completed.emit(building)


## Takes a building out of the match without the consequences of a defeat (cancelled sites).
func remove_building(building: GameBuilding) -> void:
	buildings.erase(building)
	building.queue_free()


func has_completed(team: int, building_id: StringName) -> bool:
	return building_id.is_empty() or buildings.any(func(b: GameBuilding) -> bool:
		return b.team == team and b.is_completed and b.data.id == building_id)


func headquarters_of(team: int) -> GameBuilding:
	for building in buildings:
		if building.team == team and building.data.is_headquarters():
			return building
	return null


func team_color(team: int) -> Color:
	return VisualRegistry.FACTION_COLORS[factions[team]] if factions.has(team) else VisualRegistry.NEUTRAL_COLOR


## True when `team` sees `entity` now. A team always sees its own entities.
func is_visible_to(team: int, entity: BaseEntity) -> bool:
	return entity.team == team or vision.get_vision_grid().is_entity_visible(team, entity.entity_id)


func is_ground_visible_to(team: int, point: Vector2) -> bool:
	return vision.get_vision_grid().is_visible(team, Vector2i((point / vision.grid_cell_size).floor()))


## Gives up: the other side wins as if the headquarters had fallen.
func surrender(team: int) -> void:
	var headquarters := headquarters_of(team)
	if headquarters != null:
		_rules.report_destroyed(headquarters.entity_id)
		_check_result()


func elapsed_seconds() -> int:
	return _tick / GameIds.TICKS_PER_SECOND


func _configure_vision() -> void:
	vision.set_physics_process(false)
	vision.resize(Vector2(map.size))
	vision.height_aware = true
	vision.default_blocker_height = map.ridge_height
	var cells: Array[Vector2i] = []
	var cell_size := vision.grid_cell_size
	for y in int(map.size.y / cell_size):
		for x in int(map.size.x / cell_size):
			if map.is_ridge(Vector2i((Vector2(x, y) + Vector2(0.5, 0.5)) * cell_size)):
				cells.append(Vector2i(x, y))
	vision.set_blocked_cells(cells)
	vision.environment = _create_sight_geometry(cells)


# Without this geometry Cohors ignores heights and a ridge blinds even the aircraft above it. It has to have the
# cells of the vision grid, so the 1 m grids of the navigation do not fit.
func _create_sight_geometry(ridge_cells: Array[Vector2i]) -> Node:
	var size := Vector2i(map.size / vision.grid_cell_size)
	var count := size.x * size.y
	var cost := PackedInt32Array()
	cost.resize(count)
	cost.fill(100)
	var elevation := PackedFloat32Array()
	elevation.resize(count)
	var blocked := PackedByteArray()
	blocked.resize(count)
	var resource := NavigationGridResource.new()
	var error: String = resource.set_cells(size.x, size.y, vision.grid_cell_size, NavigationService.CHUNK, Vector2.ZERO, cost, elevation, blocked)
	assert(error.is_empty(), error)
	var grid := NavigationGridRuntime.new()
	grid.name = "SightGrid"
	grid.Grid = resource
	add_child(grid)
	var geometry := EnvironmentGeometryRuntime.new()
	geometry.name = "SightGeometry"
	geometry.Navigation = grid
	add_child(geometry)
	# The first commit binds the grid; only then are edits accepted.
	geometry.commit()
	for cell in ridge_cells:
		geometry.stage_occlusion(cell, OCCLUDER, map.ridge_height)
	geometry.commit()
	return geometry


func _place_map_objects() -> void:
	for type in GameIds.RESOURCES:
		var positions := map.materials_nodes if type == GameIds.MATERIALS else map.aether_nodes
		var amount := catalog.rules.materials_node_amount if type == GameIds.MATERIALS else catalog.rules.aether_node_amount
		for at in positions:
			var node := ResourceNode.create(type, at)
			entities_root.add_child(node)
			resource_nodes.append(node)
			ledger.economy.add_node(node.entity_id, type, amount)
			navigation.set_ground_blocked(Rect2i(node.footprint()), true)
	rift_site = RiftSite.create(self)
	entities_root.add_child(rift_site)
	rift_site.start()
	navigation.set_ground_blocked(MapDefinition.node_rect(map.rift_site), true)
	placement.occupy(MapDefinition.node_rect(map.rift_site).grow(ceili(catalog.rules.rift_radius)))


func _place_team(team: int) -> void:
	var data := catalog.headquarters_of(factions[team])
	var center := map.starts[team]
	var headquarters := spawn_building(data, team, center)
	headquarters.reservation = placement.occupy(Rect2i(headquarters.footprint()))
	navigation.set_ground_blocked(Rect2i(headquarters.footprint()), true)
	complete_building(headquarters)
	_rules.add_team(team, team, {"type": "key_entity", "tag": HEADQUARTERS_TAG})
	_rules.add_entity(headquarters.entity_id, team, PackedStringArray([HEADQUARTERS_TAG]))
	ledger.deposit(team, GameIds.MATERIALS, catalog.rules.start_materials)
	ledger.deposit(team, GameIds.AETHER, catalog.rules.start_aether)
	var worker := catalog.worker_of(factions[team])
	for i in catalog.rules.start_workers:
		var unit := spawn_unit(worker, team, center + Vector2(-3.0 + 2.0 * i, -data.footprint.y / 2.0 - 2.0))
		unit.brain.give(UnitOrder.on_target(UnitOrder.Type.GATHER, _nearest_node(center, GameIds.MATERIALS)))


func _nearest_node(from: Vector2, type: StringName) -> ResourceNode:
	var best: ResourceNode
	for node in resource_nodes:
		if node.type == type and (best == null or from.distance_to(node.ground()) < from.distance_to(best.ground())):
			best = node
	return best


func _on_unit_died(unit: GameUnit) -> void:
	units.erase(unit)
	harvest.forget(unit)
	combat.forget(unit)
	abilities.forget(unit)
	ledger.population.remove(unit.entity_id)
	unit_died.emit(unit)
	unit.queue_free()


func _on_building_destroyed(building: GameBuilding) -> void:
	buildings.erase(building)
	construction.release(building)
	production.forget(building)
	if building.is_completed:
		if building.data.storage > 0:
			ledger.add_capacity(building.team, -building.data.storage)
		ledger.population.remove(building.entity_id)
	if building.data.is_headquarters():
		_rules.report_destroyed(building.entity_id)
	building_destroyed.emit(building)
	building.queue_free()


func _on_node_depleted(id: int, _type: String) -> void:
	# Raised in the middle of a harvest step: the worker still needs the node to finish it.
	_remove_node.call_deferred(id)


func _remove_node(id: int) -> void:
	var node := registry.resolve(id) as ResourceNode
	if node == null:
		return
	resource_nodes.erase(node)
	navigation.set_ground_blocked(Rect2i(node.footprint()), false)
	ledger.economy.remove_node(id)
	node.queue_free()


func _check_result() -> void:
	_rules.commit(_tick)
	for event: Dictionary in _rules.drain_events():
		if event["type"] == "match_ended":
			is_over = true
			var winners: Array = Array(event["winners"])
			match_ended.emit(winners[0] if winners.size() == 1 else GameIds.NEUTRAL)
