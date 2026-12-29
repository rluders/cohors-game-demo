class_name MatchWorld
extends Node3D
## One running match: owns the entities, builds the services and steps them in a fixed order, 30 times a second.
## Nothing here knows about the HUD; the interface listens to these signals and calls these services.

signal unit_spawned(unit: GameUnit)
signal unit_died(unit: GameUnit)
signal unit_downed(unit: GameUnit)
signal unit_rescued(unit: GameUnit)
signal building_completed(building: GameBuilding)
signal building_destroyed(building: GameBuilding)
signal entity_attacked(entity: BaseEntity)
signal match_ended(winner: int)

const HEADQUARTERS_TAG := "hq"
## Sight is recomputed this often, in ticks.
const VISION_TICKS := 3

@export var registry: EntityRegistry
@export var movement: MovementSystem
@export var vision: VisionManager
@export var entities_root: Node3D

var catalog: ContentCatalog
var map: BattlefieldMap
var factions := {}
## The units that can act.
var units: Array[GameUnit] = []
## The soldiers who are down (GDD: Downed soldiers). They are in no other list, so nothing in the match counts on them.
var fallen: Array[GameUnit] = []
var buildings: Array[GameBuilding] = []
var resource_nodes: Array[ResourceNode] = []

var navigation: NavigationService
var placement: PlacementWorld
var ledger: TeamLedger
var combat: CombatService
var cover: CoverService
var refuge: RefugeService
var squads: SquadService
var fear: FearService
var suppression: SuppressionService
var memory: MemoryService
var harvest: HarvestService
var _depleted: Array[int] = []
var abilities: AbilityService
var upgrades: UpgradeService
var construction: ConstructionService
var production: ProductionService
var rift_site: RiftSite
var commanders: Array[AiCommander] = []
## Off: the computer players do nothing.
var commanders_enabled := true
var map_view: MapView
var is_over := false
## Cohors E-04 events: damage and destruction of every entity.
var combat_events := EventChannel.new()

var _rules := MatchRulesBridge.new()
var _tick := 0
var _started := false


## Builds the world and starts the match. `team_factions` maps each team id to its faction, and `ai_levels` a computer
## player to its AiLevel (Hard without one).
func start(definition: BattlefieldMap, team_factions: Dictionary, ai_teams: Array[int], ai_levels := {}) -> void:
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
	memory = MemoryService.new(self)
	placement = PlacementWorld.new(map)
	ledger = TeamLedger.new(catalog.rules.supply_cap)
	cover = CoverService.new(self)
	refuge = RefugeService.new(self)
	squads = SquadService.new(self)
	combat_events.domain = &"combat"
	combat_events.warn_without_listeners = false
	abilities = AbilityService.new(self)
	abilities.effect_changed.connect(func(unit: GameUnit, effect: EffectData) -> void: unit.show_effect(effect))
	suppression = SuppressionService.new(self)
	fear = FearService.new(self)
	combat = CombatService.new()
	combat.name = "Combat"
	add_child(combat)
	combat.setup(self)
	upgrades = UpgradeService.new(self)
	harvest = HarvestService.new(self)
	construction = ConstructionService.new(self)
	production = ProductionService.new(self)
	ledger.economy.resource_depleted.connect(_on_node_depleted)
	_place_map_objects()
	for team in GameIds.TEAMS:
		_place_team(team)
	for team in ai_teams:
		commanders.append(AiCommander.new(self, team, ai_levels.get(team, AiLevel.new())))
	_started = true


func _physics_process(_delta: float) -> void:
	if _started and not is_over:
		step()


## One simulation tick. The order is part of the design: sight, suppression, fear, orders, abilities, movement, combat, the
## fallen, work, objectives, result. Everything that has a clock is advanced from here, so a match plays the same at any frame rate.
func step() -> void:
	_tick += 1
	if _tick % VISION_TICKS == 1:
		vision.step_backend()
	if commanders_enabled:
		for commander in commanders:
			commander.tick()
	suppression.tick(units)
	fear.tick(units)
	for unit in units.duplicate():
		if unit.is_alive():
			unit.brain.tick()
	abilities.tick()
	movement.step(1.0 / GameIds.TICKS_PER_SECOND)
	combat.tick(units, buildings)
	for unit in fallen.duplicate():
		unit.downed.tick()
	harvest.tick()
	_depleted.map(_remove_node)
	_depleted.clear()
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
	suppression.open(unit)
	squads.open(unit)
	fear.open(unit)
	# Without an order it is idle, and an idle unit defends itself.
	unit.brain.stop()
	unit.died.connect(_on_unit_died)
	unit.went_down.connect(_on_unit_downed)
	unit.rescued.connect(_on_unit_rescued)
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
	vision.auto_step = false
	vision.resize(Vector2(map.size))
	vision.height_aware = true
	var cells: Array[Vector2i] = []
	var cell_size := vision.grid_cell_size
	for y in int(map.size.y / cell_size):
		for x in int(map.size.x / cell_size):
			if map.is_ridge(Vector2i((Vector2(x, y) + Vector2(0.5, 0.5)) * cell_size)):
				cells.append(Vector2i(x, y))
	# With a height, an aircraft sees over a ridge that hides everything from the ground.
	vision.set_blocked_cells(cells, true, map.ridge_height)


func _place_map_objects() -> void:
	for wall in map.low_walls:
		placement.occupy(wall)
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
	navigation.set_ground_blocked(BattlefieldMap.node_rect(map.rift_site), true)
	placement.occupy(BattlefieldMap.node_rect(map.rift_site).grow(ceili(catalog.rules.rift_radius)))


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


## The nearest comrade within `reach` who is down and whom nobody helps or is on the way to; null without one.
func fallen_near(helper: GameUnit, reach: float) -> GameUnit:
	var best: GameUnit
	for unit in fallen:
		var distance := unit.ground().distance_to(helper.ground())
		if unit.team == helper.team and distance <= reach and (best == null or distance < best.ground().distance_to(helper.ground())) \
				and not units.any(func(u: GameUnit) -> bool:
					return u != helper and u.brain.order != null and u.brain.order.type == UnitOrder.Type.RESCUE and u.brain.order.target == unit):
			best = unit
	return best


## What a worker of `team` could repair within `reach` of `point`: the nearest vehicle on the ground, else the nearest
## building. Nothing that another worker repairs already; null without one.
func damaged_near(team: int, point: Vector2, reach: float) -> BaseEntity:
	var candidates: Array[BaseEntity] = []
	candidates.assign(units.filter(func(u: GameUnit) -> bool: return u.data.is_repairable() and u.data.domain == GameIds.GROUND))
	candidates.append_array(buildings.filter(func(b: GameBuilding) -> bool: return b.is_completed))
	var best: BaseEntity
	var best_distance := INF
	for entity in candidates:
		if entity.team != team or not entity.is_alive() or entity.health.current_health >= entity.health.max_health:
			continue
		if best is GameUnit and entity is GameBuilding:
			break
		var distance := NavigationService.distance_to(entity.footprint(), point) if entity is GameBuilding else point.distance_to(entity.ground())
		if distance <= reach and distance < best_distance and not units.any(func(u: GameUnit) -> bool: return u.brain.is_repairing(entity)):
			best = entity
			best_distance = distance
	return best


## The comrade on foot within `reach` with the smallest share of health left; null when all are well.
func wounded_near(healer: GameUnit, reach: float) -> GameUnit:
	var worst: GameUnit
	for unit in units:
		if unit != healer and unit.team == healer.team and unit.is_wounded() and unit.ground().distance_to(healer.ground()) <= reach \
				and (worst == null or unit.health_share() < worst.health_share()):
			worst = unit
	return worst


func _on_unit_downed(unit: GameUnit) -> void:
	units.erase(unit)
	fallen.append(unit)
	unit.brain.stop()
	cover.release(unit)
	abilities.close(unit)
	memory.report_loss(unit)
	unit_downed.emit(unit)


func _on_unit_rescued(unit: GameUnit) -> void:
	fallen.erase(unit)
	units.append(unit)
	upgrades.catch_up(unit)
	abilities.open(unit)
	unit.brain.stop()
	squads.rejoin(unit)
	unit_rescued.emit(unit)


func _on_unit_died(unit: GameUnit) -> void:
	memory.report_death(unit)
	units.erase(unit)
	fallen.erase(unit)
	harvest.forget(unit)
	cover.release(unit)
	abilities.forget(unit)
	suppression.forget(unit)
	squads.forget(unit)
	fear.forget(unit)
	ledger.population.remove(unit.entity_id)
	unit_died.emit(unit)
	_remove(unit)


func _on_building_destroyed(building: GameBuilding) -> void:
	memory.report_death(building)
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
	_remove(building)


# Out of the registry at once: the node itself lives until the next frame, and until then the enemy would see the dead.
func _remove(entity: BaseEntity) -> void:
	registry.unregister(entity.entity_id)
	entity.queue_free()


func _on_node_depleted(id: int, _type: String) -> void:
	# Raised in the middle of a harvest step: the worker still needs the node to finish it. Removed in the same tick
	# and not in the next frame, or a match would depend on the frame rate.
	_depleted.append(id)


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
