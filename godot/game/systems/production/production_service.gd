class_name ProductionService
extends RefCounted
## Payment, spawning and rally of produced units, and payment of research (GDD: Production, Upgrades). The queue
## itself is Cohors'. It only holds scenes, so an empty scene stands for each upgrade.

const RETRY_TICKS := 15

var _world: MatchWorld
var _tick := 0
# Finished units that found no free exit: {building, data}.
var _held: Array[Dictionary] = []
# Upgrade -> the scene that stands for it, and back.
var _token_of := {}
var _upgrade_of := {}


## Answers ProductionComponent's search for an exit cell, in the domain of the unit being finished.
class ExitWorld extends RefCounted:
	var navigation: NavigationService
	var building: GameBuilding
	var catalog: ContentCatalog

	func query(outline: PackedVector2Array) -> int:
		var data := ProductionService.unit_of(building.production.get_scene(0), catalog)
		var center := (outline[0] + outline[2]) / 2
		return 0 if data != null and navigation.fits(data.domain, center, data.radius) else 2


func _init(world: MatchWorld) -> void:
	_world = world


## Prepares the queue of a building that was just completed.
func open(building: GameBuilding) -> void:
	if building.production == null:
		return
	var exits := ExitWorld.new()
	exits.navigation = _world.navigation
	exits.building = building
	exits.catalog = _world.catalog
	building.production.placement_world = exits
	building.production.use_population(_world.ledger.population, building.team)
	# Advanced from tick(), with the rest of the simulation.
	building.production.auto_step = false
	building.production.production_completed.connect(_on_completed.bind(building))


## Pays for and queues a unit. Returns "" or the reason it is refused.
func enqueue(building: GameBuilding, data: UnitData) -> String:
	if not building.is_completed or not building.data.produces.has(data.id):
		return "Not available"
	return _pay_and_queue(building, data, load(data.scene_path()), data.production_seconds, data.supply)


## Pays for and queues the research of an upgrade. Returns "" or the reason it is refused.
func research(building: GameBuilding, upgrade: UpgradeData) -> String:
	if not building.is_completed or building.data.id != upgrade.building:
		return "Not available"
	var problem := _world.upgrades.problem(building.team, upgrade)
	if problem.is_empty():
		problem = _pay_and_queue(building, upgrade, _token(upgrade), upgrade.seconds, 0)
		if problem.is_empty():
			_world.upgrades.set_queued(building.team, upgrade, true)
	return problem


func _pay_and_queue(building: GameBuilding, data: Resource, scene: PackedScene, seconds: float, supply: int) -> String:
	if building.production.is_full():
		return "Queue full"
	var missing := _world.ledger.missing(building.team, data.cost())
	if not missing.is_empty():
		return "Not enough %s" % String(missing).capitalize()
	_world.ledger.spend(building.team, data.cost())
	building.production.request(scene, seconds, 0, supply)
	return ""


func cancel(building: GameBuilding, index: int) -> void:
	var data := item_of(building.production.get_scene(index))
	if data != null and building.production.cancel(index) >= 0:
		if data is UpgradeData:
			_world.upgrades.set_queued(building.team, data, false)
		_world.ledger.refund(building.team, data.cost(), _world.catalog.rules.production_refund_percent)


## The units and upgrades in the queue, the one in progress first.
func queue_of(building: GameBuilding) -> Array[Resource]:
	var queue: Array[Resource] = []
	for i in building.production.get_count():
		queue.append(item_of(building.production.get_scene(i)))
	return queue


func is_exit_blocked(building: GameBuilding) -> bool:
	return _held.any(func(entry: Dictionary) -> bool: return entry["building"] == building)


## A building that is gone takes its queue with it; what was paid is lost, but the research can start again.
func forget(building: GameBuilding) -> void:
	if building.production != null:
		for item in queue_of(building):
			if item is UpgradeData:
				_world.upgrades.set_queued(building.team, item, false)
	_held = _held.filter(func(entry: Dictionary) -> bool: return entry["building"] != building)


func tick(buildings: Array[GameBuilding]) -> void:
	_tick += 1
	for building in buildings:
		if building.is_completed and building.production != null:
			building.production.advance(1.0 / GameIds.TICKS_PER_SECOND)
	if _held.is_empty() or _tick % RETRY_TICKS != 0:
		return
	for entry in _held.duplicate():
		var building: GameBuilding = entry["building"]
		var data: UnitData = entry["data"]
		var exit := _free_exit(building, data)
		if exit != Vector2.INF:
			_held.erase(entry)
			_spawn(building, data, exit)


## What a queued scene stands for: UnitData, UpgradeData, or null.
func item_of(scene: PackedScene) -> Resource:
	return _upgrade_of[scene] if _upgrade_of.has(scene) else unit_of(scene, _world.catalog)


static func unit_of(scene: PackedScene, catalog: ContentCatalog) -> UnitData:
	return catalog.unit(scene.resource_path.get_file().get_basename()) if scene != null else null


func _on_completed(scene: PackedScene, exit: Vector2, _rally: Dictionary, building: GameBuilding) -> void:
	if _upgrade_of.has(scene):
		_world.upgrades.complete(building.team, _upgrade_of[scene])
		return
	var data := unit_of(scene, _world.catalog)
	if exit == Vector2.INF:
		_held.append({"building": building, "data": data})
	else:
		_spawn(building, data, exit)


func _spawn(building: GameBuilding, data: UnitData, exit: Vector2) -> void:
	var unit := _world.spawn_unit(data, building.team, exit)
	var rally := building.production.get_rally()
	match rally["kind"]:
		ProductionComponent.RALLY_POINT:
			unit.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, rally["position"]))
		ProductionComponent.RALLY_ENTITY:
			var target: Node3D = _world.registry.resolve(rally["target"])
			if target == null:
				unit.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, rally["position"]))
			elif target.team != unit.team and target.team != GameIds.NEUTRAL:
				unit.brain.give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, rally["position"]))
			else:
				unit.brain.give(unit.brain.order_for(target))


func _token(upgrade: UpgradeData) -> PackedScene:
	if not _token_of.has(upgrade):
		var scene := PackedScene.new()
		_token_of[upgrade] = scene
		_upgrade_of[scene] = upgrade
	return _token_of[upgrade]


func _free_exit(building: GameBuilding, data: UnitData) -> Vector2:
	var area := building.footprint()
	for ring in range(1, _world.catalog.rules.production_exit_rings + 1):
		var border := area.grow(ring - 0.5)
		for i in 4 * int(border.size.x + border.size.y):
			var candidate := NavigationService.edge_point(border, border.get_center() + Vector2.from_angle(i * 0.3) * 100.0)
			if _world.navigation.fits(data.domain, candidate, data.radius):
				return candidate
	return Vector2.INF
