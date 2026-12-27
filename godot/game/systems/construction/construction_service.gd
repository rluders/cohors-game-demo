class_name ConstructionService
extends RefCounted
## Placement rules, payment and builder work (GDD: Construction) on top of the Cohors ConstructionBridge.

const CONSTRAINTS: Array[StringName] = [&"check_technology", &"check_cost", &"check_site", &"check_clearance", &"check_units", &"check_sight"]

## Placement and progress of the sites.
var bridge := ConstructionBridge.new()

var _world: MatchWorld
var _definitions := {}
var _building_of := {}
var _site_of := {}
# Site id -> builders that worked on it this tick.
var _workers := {}
var _next_request := 1
var _tick := 0
# Footprints that still have units standing in them: building -> cells to block for movement.
var _clearing := {}
# What the constraints judge; set around every preview and commit.
var _team := 0
var _data: BuildingData


func _init(world: MatchWorld) -> void:
	_world = world
	bridge.configure(world.placement)
	for constraint in CONSTRAINTS:
		bridge.add_constraint(constraint, Callable(self, constraint))
	bridge.site_completed.connect(_on_completed)


## Where `data` would stand if placed at `point`: on the grid, or on the nearest coastal pad.
func snap(data: BuildingData, point: Vector2) -> Vector2:
	var size := Vector2(data.footprint)
	if data.site == BuildingData.Site.COASTAL:
		var pads := _world.map.coastal_pads.duplicate()
		pads.sort_custom(func(a: Rect2i, b: Rect2i) -> bool:
			return Vector2(a.get_center()).distance_squared_to(point) < Vector2(b.get_center()).distance_squared_to(point))
		return Rect2(_against_water(pads[0], data.footprint)).get_center()
	return (point - size / 2).round() + size / 2


## Whether no building stands on the coastal site around `center`.
func is_free_coast(center: Vector2) -> bool:
	return not _world.placement.has_occupant(Rect2i(Vector2i(center.floor()), Vector2i.ONE))


## "" when `team` may place `data` at the snapped `center` now, otherwise the reason to show.
func problem(team: int, data: BuildingData, center: Vector2) -> String:
	return _reason(_with_context(team, data, center, bridge.preview))


## Pays and places. Returns the new site, or null when a rule refuses it.
func place(team: int, data: BuildingData, center: Vector2) -> GameBuilding:
	var result := _with_context(team, data, center, bridge.commit)
	if not result["accepted"]:
		return null
	_world.ledger.spend(team, data.cost())
	var building := _world.spawn_building(data, team, center)
	building.reservation = bridge.get_site(result["site"])["reservation"]
	_site_of[building] = result["site"]
	_building_of[result["site"]] = building
	var missing := data.max_health * (100 - _world.catalog.rules.site_start_health_percent) / 100
	building.health.apply_damage(missing)
	building.set_progress(0.0)
	occupy_ground(building)
	return building


## The site of an unfinished building.
func site_of(building: GameBuilding) -> int:
	return _site_of[building]


## One tick of work by `builder`, which stands at the site.
func contribute(builder: GameUnit, building: GameBuilding) -> void:
	if not _site_of.has(building):
		return
	var crew: Array = _workers.get_or_add(_site_of[building], [])
	if crew.size() < _world.catalog.rules.max_builders:
		crew.append(builder.entity_id)


## Cancels an unfinished site and refunds part of its cost.
func cancel(building: GameBuilding) -> void:
	if not _site_of.has(building):
		return
	_world.ledger.refund(building.team, building.data.cost(), _world.catalog.rules.construction_refund_percent)
	bridge.cancel(_site_of[building], "player")
	_drop(building)
	_free_ground(building)
	_world.remove_building(building)


## Releases the ground of a building that was destroyed, finished or not.
func release(building: GameBuilding) -> void:
	if _site_of.has(building):
		bridge.fail(_site_of[building], "destroyed")
		_drop(building)
	else:
		_world.placement.release(building.reservation)
	_free_ground(building)


## Blocks the footprint for movement as soon as nobody stands in it.
func occupy_ground(building: GameBuilding) -> void:
	_clearing[building] = Rect2i(building.footprint())


func tick() -> void:
	_tick += 1
	_clear_footprints()
	var sites := PackedInt64Array()
	var builders := PackedInt64Array()
	var amounts := PackedInt64Array()
	for site: int in _workers:
		for builder: int in _workers[site]:
			sites.append(site)
			builders.append(builder)
			amounts.append(_world.catalog.rules.builder_work_per_second)
	_workers.clear()
	if sites.is_empty():
		return
	bridge.contribute_batch(sites, builders, amounts, _tick)
	var touched := {}
	for site in sites:
		touched[site] = true
	for site: int in touched:
		if _building_of.has(site):
			_show_progress(_building_of[site], bridge.get_site(site).get("progress", 1.0))
	bridge.step()


# --- Placement rules: "" when allowed -----------------------------------------------------------------------

func check_technology(_request: Dictionary, _outline: PackedVector2Array) -> String:
	if _data.is_headquarters():
		return "Headquarters cannot be built"
	if _world.has_completed(_team, _data.requires):
		return ""
	return "Requires %s" % _world.catalog.building(_data.requires).display_name


func check_cost(_request: Dictionary, _outline: PackedVector2Array) -> String:
	var missing := _world.ledger.missing(_team, _data.cost())
	return "" if missing.is_empty() else "Not enough %s" % String(missing).capitalize()


func check_site(_request: Dictionary, outline: PackedVector2Array) -> String:
	if _data.site == BuildingData.Site.LAND:
		return ""
	var area := PlacementWorld.cells_of(outline)
	for pad in _world.map.coastal_pads:
		if area == _against_water(pad, _data.footprint):
			return ""
	return "Needs a coastal build site"


func check_clearance(_request: Dictionary, outline: PackedVector2Array) -> String:
	var area := PlacementWorld.cells_of(outline)
	var rules := _world.catalog.rules
	if _world.placement.has_occupant(area.grow(rules.placement_clearance)):
		return "Too close to another structure"
	for node in _world.resource_nodes:
		if Rect2i(node.footprint()).grow(rules.node_clearance).intersects(area):
			return "Too close to a resource"
	return ""


func check_units(_request: Dictionary, outline: PackedVector2Array) -> String:
	var area := Rect2(PlacementWorld.cells_of(outline))
	for unit in _world.units:
		if unit.team != _team and unit.data.domain == GameIds.GROUND and area.has_point(unit.ground()):
			return "Area occupied"
	return ""


func check_sight(_request: Dictionary, outline: PackedVector2Array) -> String:
	for corner in outline:
		# Just inside the footprint: a corner on a cell border belongs to the cell the building covers.
		if not _world.is_ground_visible_to(_team, corner.move_toward((outline[0] + outline[2]) / 2, 0.1)):
			return "Not in sight"
	return ""


# ------------------------------------------------------------------------------------------------------------

func _with_context(team: int, data: BuildingData, center: Vector2, action: Callable) -> Dictionary:
	_team = team
	_data = data
	_next_request += 1
	return action.call({"definition": _definition_of(data), "request_id": _next_request, "position": center})


func _reason(result: Dictionary) -> String:
	if result["accepted"]:
		return ""
	for violation: Dictionary in result["violations"]:
		# Rule violations carry the text of the constraint; the others are about the ground itself.
		if CONSTRAINTS.has(StringName(violation.get("source", ""))):
			return violation.get("detail", "Not allowed")
	return "Blocked ground"


func _definition_of(data: BuildingData) -> BuildingDefinition:
	if not _definitions.has(data.id):
		var definition := BuildingDefinition.new()
		definition.DefinitionKey = data.id
		definition.Size = Vector2(data.footprint)
		# Work is counted in units of one work point per tick, so a tick's contribution stays an integer.
		definition.RequiredWork = data.work * GameIds.TICKS_PER_SECOND
		_definitions[data.id] = definition
	return _definitions[data.id]


# A pad may be deeper than the building: the building always touches the water.
func _against_water(pad: Rect2i, footprint: Vector2i) -> Rect2i:
	var at := pad.position + Vector2i((pad.size.x - footprint.x) / 2, 0)
	if not _world.map.is_water(pad.position + Vector2i.UP):
		at.y = pad.end.y - footprint.y
	return Rect2i(at, footprint)


func _show_progress(building: GameBuilding, value: float) -> void:
	var rules := _world.catalog.rules
	var start := rules.site_start_health_percent / 100.0
	var gained := roundi(building.data.max_health * (1.0 - start) * value) - roundi(building.data.max_health * (1.0 - start) * building.progress)
	building.health.repair(gained)
	building.set_progress(value)


func _on_completed(site: Dictionary) -> void:
	var building: GameBuilding = _building_of[site["id"]]
	_show_progress(building, 1.0)
	_drop(building)
	_world.complete_building(building)


func _free_ground(building: GameBuilding) -> void:
	# Not blocked yet while units were still walking out of it.
	if not _clearing.erase(building):
		_world.navigation.set_ground_blocked(Rect2i(building.footprint()), false)


func _drop(building: GameBuilding) -> void:
	_building_of.erase(_site_of[building])
	_site_of.erase(building)


# Units inside a new footprint walk out first, so nobody is ever trapped in a building.
func _clear_footprints() -> void:
	for building: GameBuilding in _clearing.keys():
		var cells: Rect2i = _clearing[building]
		var occupied := false
		for unit in _world.units:
			if unit.data.domain != GameIds.GROUND or not Rect2(cells).grow(unit.data.radius * 0.5).has_point(unit.ground()):
				continue
			occupied = true
			if not unit.is_moving():
				unit.go_to(_way_out(unit, Rect2(cells)))
		if not occupied:
			_world.navigation.set_ground_blocked(cells, true)
			_clearing.erase(building)


func _way_out(unit: GameUnit, area: Rect2) -> Vector2:
	var at := unit.ground()
	var gap := unit.data.radius + 1.0
	var exits: Array[Vector2] = [
		Vector2(area.position.x - gap, at.y), Vector2(area.end.x + gap, at.y),
		Vector2(at.x, area.position.y - gap), Vector2(at.x, area.end.y + gap)]
	exits = exits.filter(func(p: Vector2) -> bool: return _world.navigation.is_free(GameIds.GROUND, p))
	exits.sort_custom(func(a: Vector2, b: Vector2) -> bool: return at.distance_squared_to(a) < at.distance_squared_to(b))
	return exits[0] if not exits.is_empty() else at
