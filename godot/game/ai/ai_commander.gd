class_name AiCommander
extends RefCounted
## The opponent (GDD: AI Opponent). Its level sets how often it thinks. It uses the same services and orders as the player,
## and knows only what its team sees and remembers (MemoryService) plus the map itself (start positions, nodes, the Rift Site).

const SQUAD_SIZE := 6
## The AI repairs only with this many workers, and this much Materials in stock.
const WORKERS_TO_SPARE := 4
const REPAIR_RESERVE := 60
## An attack with less than this share left turns back, to this far in front of the headquarters.
const LOST_SHARE := 0.4
const HOME_GUARD := 12.0
const AETHER_WORKERS := 2
## Enough Aether in store: its workers go back to Materials.
const AETHER_RESERVE := 200
const SUPPLY_MARGIN := 4
## Below this army size it buys whatever it can afford instead of saving for heavy units.
const SAVING_ARMY := 4
const DEFENSE_RADIUS := 35.0
const RIFT_GROUP := 5
## Defenders get a new order only when the threat has moved further than this.
const SAME_PLACE := 12.0
## An attack leaves the Rift Site when this share of it is there, or after this long.
const GATHER_RADIUS := 14.0
const GATHERED_SHARE := 0.8
const GATHER_SECONDS := 45
const PLACEMENT_RINGS := 12
## New soldiers wait this far in front of the headquarters.
const RALLY_DISTANCE := 14.0
## One Aether is worth this many Materials: it is the scarcer of the two.
const AETHER_WORTH := 2
const LARGEST_PRODUCER_COUNT := 3
## It trains one healer for this many soldiers.
const PEOPLE_PER_HEALER := 5
## Research starts at this army size.
const RESEARCH_ARMY := 6
## An ability with an area waits for this many enemies in it.
const AREA_VICTIMS := 3
## A scout leaves at this army size, and the next one this long after it.
const SCOUTING_ARMY := 3
const SCOUT_SECONDS := 150
## A scout stays away from places where the team has lately lost more than this.
const SCOUT_COURAGE := 0.5
## How far in front of the enemy headquarters a scout turns back.
const SCOUT_DISTANCE := 28.0
## Workers do not walk further than this from a deposit to a drop-off.
const DROP_OFF_REACH := 30.0
## It builds a drop-off at an outer deposit when less than this share is left in those it uses.
const EXPANSION_SHARE := 0.2

var _world: MatchWorld
var _team: int
var _ticks := 0
var _level: AiLevel
var _fleet: AiFleet
var _attack_size: int
var _attackers: Array[GameUnit] = []
# How many the last attack started with.
var _attack_strength := 0
# The attackers wait for each other at the Rift Site until this tick; 0 once they are on their way.
var _gather_until := 0
var _scout: GameUnit
var _next_scout := 0


func _init(world: MatchWorld, team: int, level := AiLevel.new()) -> void:
	_world = world
	_team = team
	_level = level
	_fleet = AiFleet.new(world, team, level)
	_attack_size = level.first_attack
	# Teams think in different ticks.
	_ticks = team * 7


func tick() -> void:
	_ticks += 1
	if _ticks % _level.think_ticks != 0 or _world.headquarters_of(_team) == null:
		return
	var workers := _own_units(true)
	_run_repairs(workers)
	_run_economy(workers)
	_run_construction(workers)
	if _level.is_skilled:
		_run_research()
	_run_production(workers)
	if _level.is_skilled:
		_run_scouting()
	_run_army()
	_fleet.think(_ticks)
	if _level.is_skilled:
		_run_abilities()


# One worker at a time repairs what is damaged at the base; the others go on gathering.
func _run_repairs(workers: Array[GameUnit]) -> void:
	if workers.size() < WORKERS_TO_SPARE or _world.ledger.amount(_team, GameIds.MATERIALS) < REPAIR_RESERVE \
			or workers.any(func(w: GameUnit) -> bool: return w.brain.order != null and w.brain.order.type == UnitOrder.Type.REPAIR):
		return
	var home := _world.headquarters_of(_team).ground()
	var damaged := _world.damaged_near(_team, home, DEFENSE_RADIUS)
	if damaged == null or _visible_enemy_near(damaged.ground() if damaged is GameUnit else damaged.footprint().get_center(), DEFENSE_RADIUS / 2.0) != null:
		return
	var free := workers.filter(func(w: GameUnit) -> bool: return w.brain.order == null or w.brain.order.type == UnitOrder.Type.GATHER)
	if not free.is_empty():
		free[0].brain.give(UnitOrder.on_target(UnitOrder.Type.REPAIR, damaged))


func _run_economy(workers: Array[GameUnit]) -> void:
	var on_aether := workers.filter(func(w: GameUnit) -> bool: return _gathers(w, GameIds.AETHER)).size()
	for worker in workers:
		if not worker.brain.is_idle():
			continue
		var type := GameIds.AETHER if _wants_aether() and on_aether < AETHER_WORKERS else GameIds.MATERIALS
		var node := _nearest_node(type)
		if node == null:
			node = _nearest_node(GameIds.MATERIALS)
		if node != null:
			worker.brain.give(UnitOrder.on_target(UnitOrder.Type.GATHER, node))
			on_aether += int(type == GameIds.AETHER)
	if _world.ledger.amount(_team, GameIds.AETHER) >= AETHER_RESERVE and _nearest_node(GameIds.MATERIALS) != null:
		for worker in workers:
			if _gathers(worker, GameIds.AETHER) and _world.harvest.carried(worker) == 0:
				worker.brain.give(UnitOrder.on_target(UnitOrder.Type.GATHER, _nearest_node(GameIds.MATERIALS)))
	# The first Aether workers are taken off Materials once a second-tier structure is within reach.
	if _wants_aether() and on_aether < AETHER_WORKERS and _nearest_node(GameIds.AETHER) != null:
		for worker in workers:
			if _gathers(worker, GameIds.MATERIALS) and _world.harvest.carried(worker) == 0:
				worker.brain.give(UnitOrder.on_target(UnitOrder.Type.GATHER, _nearest_node(GameIds.AETHER)))
				return


func _run_construction(workers: Array[GameUnit]) -> void:
	if workers.is_empty():
		return
	for building in _own_buildings():
		if not building.is_completed:
			if not workers.any(func(w: GameUnit) -> bool: return w.brain.order != null and w.brain.order.target == building):
				_nearest_to(workers, building.ground()).brain.give(UnitOrder.on_target(UnitOrder.Type.BUILD, building))
			return
	var next := _next_building()
	if next == null or not _world.ledger.missing(_team, next.cost()).is_empty():
		return
	if next.site == BuildingData.Site.COASTAL:
		_build_at_the_coast(next, workers)
		return
	var outer := _expansion_node() if next.is_drop_off else null
	if outer != null and not _world.is_ground_visible_to(_team, outer.ground()):
		# Nothing can be built out of sight, so a worker goes ahead and starts to gather there.
		if not workers.any(func(w: GameUnit) -> bool: return w.brain.order != null and w.brain.order.target == outer):
			_nearest_to(workers, outer.ground()).brain.give(UnitOrder.on_target(UnitOrder.Type.GATHER, outer))
		return
	var at := _find_place(next, outer.ground() if outer != null else _world.headquarters_of(_team).ground())
	if at == Vector2.INF:
		return
	var site := _world.construction.place(_team, next, at)
	if site != null:
		_nearest_to(workers, at).brain.give(UnitOrder.on_target(UnitOrder.Type.BUILD, site))


# The shore is out of sight of the base, so a worker goes there first.
func _build_at_the_coast(data: BuildingData, workers: Array[GameUnit]) -> void:
	var at := _fleet.coast_for(data)
	if _world.construction.problem(_team, data, at).is_empty():
		var site := _world.construction.place(_team, data, at)
		_nearest_to(workers, at).brain.give(UnitOrder.on_target(UnitOrder.Type.BUILD, site))
	elif not _world.is_ground_visible_to(_team, at) and not workers.any(func(w: GameUnit) -> bool: return w.brain.order != null and w.brain.order.point == at):
		_nearest_to(workers, at).brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, at))


# One upgrade at a time, once there is an army that profits from it and nothing to build.
func _run_research() -> void:
	if _own_units(false).size() < RESEARCH_ARMY or _next_building() != null:
		return
	var next: TeamUpgradeData
	var place: GameBuilding
	for building in _own_buildings():
		for upgrade in _world.catalog.upgrades_at(building.data.id):
			if _world.upgrades.is_queued(_team, upgrade):
				return
			if next == null and building.is_completed and building.production.get_count() < _level.queue_depth \
					and not _world.upgrades.owns(_team, upgrade) and _world.ledger.missing(_team, upgrade.cost()).is_empty():
				next = upgrade
				place = building
	if next != null:
		_world.production.research(place, next)


func _run_production(workers: Array[GameUnit]) -> void:
	# Saving up for the next structure, then for the most expensive unit, comes before a longer unit queue. Workers
	# come before both, except when supply is what is missing: without it there are soon no more workers either.
	var saving := _next_building()
	var reserve := saving.cost_materials if saving != null else 0
	var army_size := _own_units(false).size()
	var producers := _own_buildings().filter(func(b: GameBuilding) -> bool:
		return b.is_completed and b.production != null and not _world.production.is_exit_blocked(b))
	producers.sort_custom(func(a: GameBuilding, b: GameBuilding) -> bool: return a.data.cost_aether > b.data.cost_aether)
	for building: GameBuilding in producers:
		_set_rally(building)
		if building.production.get_count() >= _level.queue_depth:
			continue
		var choice := _choose_unit(building, workers.size())
		if choice == null:
			continue
		var is_first := choice.is_worker() and (saving == null or saving.supply == 0)
		if _world.ledger.amount(_team, GameIds.MATERIALS) >= choice.cost_materials + (0 if is_first else reserve):
			_world.production.enqueue(building, choice)
		elif army_size >= SAVING_ARMY and building.production.get_count() == 0 and not choice.is_worker():
			reserve += choice.cost_materials


# New workers go straight to the Materials, and new soldiers to the front of the base.
func _set_rally(building: GameBuilding) -> void:
	if building.data.is_headquarters():
		var node := _nearest_node(GameIds.MATERIALS)
		if node != null and building.production.get_rally()["target"] != node.entity_id:
			building.production.set_rally_target(node.entity_id, node.ground())
	elif building.data.site != BuildingData.Site.COASTAL and not building.production.has_rally():
		var home := _world.map.starts[_team]
		building.production.set_rally_point(home + (_world.map.starts[_enemy()] - home).normalized() * RALLY_DISTANCE)


# The fastest idle soldier looks at the outer deposits and at the front of the enemy base, then comes home. It does not
# fight: what it sees decides which units the AI buys.
func _run_scouting() -> void:
	if is_instance_valid(_scout) and _scout.is_alive() and not _scout.brain.is_idle():
		return
	_scout = null
	var idle := _own_units(false).filter(func(u: GameUnit) -> bool:
		return u.data.domain == GameIds.GROUND and u.brain.is_idle() and not _attackers.has(u))
	if _ticks < _next_scout or idle.is_empty() or _own_units(false).size() < SCOUTING_ARMY:
		return
	_scout = idle[0]
	for unit: GameUnit in idle:
		if unit.data.speed > _scout.data.speed:
			_scout = unit
	_next_scout = _ticks + SCOUT_SECONDS * GameIds.TICKS_PER_SECOND
	var home := _world.headquarters_of(_team).ground()
	var enemy := _world.map.starts[_enemy()]
	var points: Array[Vector2] = []
	for node in _world.resource_nodes:
		if node.type == GameIds.MATERIALS and minf(node.ground().distance_to(home), node.ground().distance_to(enemy)) > DEFENSE_RADIUS:
			points.append(node.ground())
	points.sort_custom(func(a: Vector2, b: Vector2) -> bool: return a.y < b.y)
	points.insert(points.size() / 2, enemy + (home - enemy).normalized() * SCOUT_DISTANCE)
	points = points.filter(func(at: Vector2) -> bool: return _world.memory.danger(_team, at) <= SCOUT_COURAGE)
	points.append(home + (enemy - home).normalized() * PLACEMENT_RINGS)
	for i in points.size():
		_scout.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, points[i]), i > 0)


func _run_army() -> void:
	var army := _own_units(false).filter(func(u: GameUnit) -> bool: return u.data.domain == GameIds.GROUND and u != _scout)
	var home := _world.headquarters_of(_team).ground()
	var threat := _visible_enemy_near(home, DEFENSE_RADIUS)
	_attackers = _attackers.filter(func(u: Variant) -> bool: return is_instance_valid(u) and u.is_alive())
	if threat != null:
		for unit: GameUnit in army:
			if unit.data.can_hit(threat.data.domain) and (unit.brain.is_idle() or (not _attackers.has(unit) and not _is_advancing_on(unit, threat.ground()))):
				_advance(unit, threat.ground())
		# An aircraft over the base is no reason to call off an attack.
		if threat.data.domain != GameIds.AIR:
			return
	var reserves := army.filter(func(u: GameUnit) -> bool: return u.brain.is_idle() and not _attackers.has(u))
	if reserves.size() >= _attack_size:
		_attackers.append_array(reserves)
		_attack_strength = _attackers.size()
		_attack_size = mini(_attack_size + 2, _level.largest_attack)
		_gather_until = _ticks + GATHER_SECONDS * GameIds.TICKS_PER_SECOND
		_form_squads(reserves)
		_advance_together(_attackers, _world.map.rift_site)
	_lead_attack()
	if _world.rift_site.holder() != _team and reserves.size() >= RIFT_GROUP:
		for unit: GameUnit in reserves:
			if not _attackers.has(unit) and unit.ground().distance_to(_world.map.rift_site) > _world.catalog.rules.rift_radius - 2.0:
				_advance(unit, _world.map.rift_site + Vector2(4, 0).rotated(unit.entity_id))


# The fast ones wait for the slow ones at the Rift Site, so that an attack arrives as one.
func _lead_attack() -> void:
	if _level.is_skilled and _attackers.size() < _attack_strength * LOST_SHARE:
		# The fight is lost: save who is left, for the next attack.
		for unit in _attackers:
			unit.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, _world.map.starts[_team].move_toward(_world.map.rift_site, HOME_GUARD)))
		_attackers.clear()
		_attack_strength = 0
		return
	var has_left := _gather_until == 0
	if not has_left:
		var there := _attackers.filter(func(u: GameUnit) -> bool: return u.ground().distance_to(_world.map.rift_site) <= GATHER_RADIUS)
		if _ticks < _gather_until and there.size() < _attackers.size() * GATHERED_SHARE:
			return
		_gather_until = 0
	_advance_together(_attackers.filter(func(u: GameUnit) -> bool: return not has_left or u.brain.is_idle()), _world.map.starts[_enemy()])


# In a fight, once the first structure that costs Aether no longer competes for it.
func _run_abilities() -> void:
	if not _own_buildings().any(func(b: GameBuilding) -> bool: return b.data.cost_aether > 0):
		return
	for unit in _own_units(false):
		var ability := _world.abilities.of(unit)
		var enemy := unit.weapon.get_acquired_target() as GameUnit
		if ability == null or enemy == null:
			continue
		if ability.target != AbilityData.Target.POINT or _visible_enemies_near(enemy.ground(), ability.radius) >= AREA_VICTIMS:
			_world.abilities.use([unit] as Array[GameUnit], enemy, enemy.ground())


# --- Decisions ----------------------------------------------------------------------------------------------

# First production, then new deposits and supply as needed, then the second tier, one structure at a time.
func _next_building() -> BuildingData:
	var catalog := _world.catalog
	var owned := {}
	for building in _own_buildings():
		owned[building.data.id] = true
	var options := catalog.buildings_of(_world.factions[_team])
	for data in options:
		if data.requires == catalog.headquarters_of(_world.factions[_team]).id and not data.produces.is_empty() and not owned.has(data.id):
			return data
	if _expansion_node() != null:
		for data in options:
			if data.is_drop_off and not data.is_headquarters():
				return data
	var ledger := _world.ledger
	if ledger.supply_capacity(_team) < catalog.rules.supply_cap and ledger.supply_capacity(_team) - ledger.supply_used(_team) < SUPPLY_MARGIN:
		for data in options:
			if data.supply > 0 and not data.is_headquarters():
				return data
	# It wins on the ground, so it first opens the structure that produces its heaviest ground unit.
	for data in options:
		if data.cost_aether > 0 and not owned.has(data.id) and data.produces.any(func(id: StringName) -> bool:
				return catalog.unit(id).domain == GameIds.GROUND) and ledger.missing(_team, {GameIds.AETHER: data.cost_aether}).is_empty():
			return data
	var for_fleet := _fleet.next_building()
	if for_fleet != null and ledger.missing(_team, {GameIds.AETHER: for_fleet.cost_aether}).is_empty():
		return for_fleet
	# More Materials than the producers can spend.
	if ledger.amount(_team, GameIds.MATERIALS) >= _level.surplus:
		for data in options:
			if data.requires == catalog.headquarters_of(_world.factions[_team]).id and not data.produces.is_empty() \
					and _own_buildings().filter(func(b: GameBuilding) -> bool: return b.data == data).size() < LARGEST_PRODUCER_COUNT:
				return data
	return null


func _choose_unit(building: GameBuilding, worker_count: int) -> UnitData:
	var best: UnitData
	var best_score := -INF
	for id in building.data.produces:
		var data := _world.catalog.unit(id)
		if data.is_worker():
			return data if worker_count + building.production.get_count() < _level.worker_target else null
		if not _world.ledger.missing(_team, {GameIds.AETHER: data.cost_aether}).is_empty():
			continue
		if data.domain != GameIds.GROUND:
			if _fleet.wants(data):
				return data
			continue
		if data.is_healer():
			if _needs_healer(data):
				return data
			continue
		# The more of a unit there is, the less the next one is worth: a mix survives what counters one of them.
		var owned := _world.units.filter(func(u: GameUnit) -> bool: return u.team == _team and u.data == data).size()
		var score := _value_for_price(data) / (1 + owned)
		if score > best_score:
			best = data
			best_score = score
	return best


# One healer for every few people on foot, counting those that are being trained.
func _needs_healer(data: UnitData) -> bool:
	var people := _world.units.filter(func(u: GameUnit) -> bool:
		return u.team == _team and u.data.kind == UnitData.Kind.SOLDIER and not u.data.is_healer()).size()
	var healers := _world.units.filter(func(u: GameUnit) -> bool: return u.team == _team and u.data == data).size()
	for building in _own_buildings():
		if building.production != null and data.id in building.data.produces:
			healers += _world.production.queue_of(building).count(data)
	return people >= (healers + 1) * PEOPLE_PER_HEALER


# How long it lasts times how fast it kills what the enemy has, for its price.
func _value_for_price(data: UnitData) -> float:
	var damage_per_second := data.damage / data.cooldown * _effect_on_known_enemies(data)
	return sqrt(damage_per_second * data.max_health) / (data.cost_materials + data.cost_aether * AETHER_WORTH)


# The average multiplier of the weapon of `data` against the enemies it remembers, 0 for those it cannot hit; 1 before the first contact.
func _effect_on_known_enemies(data: UnitData) -> float:
	var known := _world.memory.soldiers_of_enemies(_team)
	if known.is_empty():
		return 1.0
	var sum := 0.0
	for enemy in known:
		if data.can_hit(enemy.domain):
			sum += _world.catalog.damage_matrix.get_multiplier(data.damage_type, enemy.armor_class)
	return sum / known.size()


func _wants_aether() -> bool:
	if _world.ledger.amount(_team, GameIds.AETHER) >= AETHER_RESERVE:
		return false
	var catalog := _world.catalog
	return catalog.buildings_of(_world.factions[_team]).any(func(data: BuildingData) -> bool:
		return data.cost_aether > 0 and _world.has_completed(_team, data.requires))


# The deposit of Materials that needs a drop-off next: null while those in reach of one last, or when none is safe.
func _expansion_node() -> ResourceNode:
	var drop_offs := _own_buildings().filter(func(b: GameBuilding) -> bool: return b.data.is_drop_off)
	var left := 0
	var home := _world.headquarters_of(_team).ground()
	var best: ResourceNode
	for node in _world.resource_nodes:
		if node.type != GameIds.MATERIALS:
			continue
		if drop_offs.any(func(b: GameBuilding) -> bool: return b.ground().distance_to(node.ground()) <= DROP_OFF_REACH):
			left += _world.ledger.economy.remaining(node.entity_id)
		elif _is_on_our_side(node) \
				and (best == null or node.ground().distance_to(home) < best.ground().distance_to(home)) \
				and _visible_enemy_near(node.ground(), DROP_OFF_REACH) == null:
			best = node
	# A base starts with two deposits.
	return best if left < 2 * _world.catalog.rules.materials_node_amount * EXPANSION_SHARE else null


# Searched as if the base were in the west: the grid rounds towards one side, and a base that is not the exact mirror
# of the other plays differently.
func _find_place(data: BuildingData, home: Vector2) -> Vector2:
	# Away from the enemy first, so the base grows behind the headquarters and keeps its front open.
	var center := _mirrored(home)
	for ring in range(2, PLACEMENT_RINGS):
		for step in 12:
			var angle := TAU * ceili(step / 2.0) / 12.0 * (1 if step % 2 == 0 else -1)
			var at := _mirrored(_world.construction.snap(data, center + Vector2.LEFT.rotated(angle) * ring * 4.0))
			if _world.construction.problem(_team, data, at).is_empty():
				return at
	return Vector2.INF


# `point` for the player in the west, its mirror image for the one in the east.
func _mirrored(point: Vector2) -> Vector2:
	return point if _world.map.starts[_team].x < _world.map.size.x / 2.0 else Vector2(_world.map.size.x - point.x, point.y)


# --- Queries ------------------------------------------------------------------------------------------------

func _enemy() -> int:
	return GameIds.ENEMY if _team == GameIds.PLAYER else GameIds.PLAYER


func _own_units(workers: bool) -> Array[GameUnit]:
	return _world.units.filter(func(u: GameUnit) -> bool: return u.team == _team and u.data.is_worker() == workers)


func _own_buildings() -> Array[GameBuilding]:
	return _world.buildings.filter(func(b: GameBuilding) -> bool: return b.team == _team)


func _gathers(worker: GameUnit, type: StringName) -> bool:
	var order := worker.brain.order
	return order != null and order.type == UnitOrder.Type.GATHER and order.target_exists() and order.target.type == type


# Never a deposit on the enemy side of the map: workers do not come back from there.
func _nearest_node(type: StringName) -> ResourceNode:
	var home := _world.headquarters_of(_team).ground()
	var best: ResourceNode
	for node in _world.resource_nodes:
		if node.type == type and _is_on_our_side(node) and (best == null or home.distance_to(node.ground()) < home.distance_to(best.ground())):
			best = node
	return best


func _is_on_our_side(node: ResourceNode) -> bool:
	return node.ground().distance_to(_world.map.starts[_team]) < node.ground().distance_to(_world.map.starts[_enemy()]) + DROP_OFF_REACH


func _nearest_to(candidates: Array[GameUnit], point: Vector2) -> GameUnit:
	var best := candidates[0]
	for unit in candidates:
		if unit.ground().distance_to(point) < best.ground().distance_to(point):
			best = unit
	return best


func _visible_enemy_near(point: Vector2, radius: float) -> GameUnit:
	for unit in _world.units:
		if unit.team != _team and unit.ground().distance_to(point) <= radius and _world.is_visible_to(_team, unit):
			return unit
	return null


func _visible_enemies_near(point: Vector2, radius: float) -> int:
	return _world.units.filter(func(u: GameUnit) -> bool:
		return u.team != _team and u.ground().distance_to(point) <= radius and _world.is_visible_to(_team, u)).size()


# A new order makes a unit drop its target, so one that is on its way to about the same place is left alone.
func _is_advancing_on(unit: GameUnit, point: Vector2) -> bool:
	var order := unit.brain.order
	return order != null and order.type == UnitOrder.Type.ATTACK_MOVE and order.point.distance_to(point) <= SAME_PLACE


# In a line, each role in its row, so that healers and long guns arrive behind the others.
func _advance_together(units: Array[GameUnit], point: Vector2) -> void:
	var places := GroupFormation.places(units, GroupFormation.Shape.LINE, point, EntityRegistryView.new(_world.registry))
	for unit in units:
		_advance(unit, places.get(unit.entity_id, point))


# Whoever is helped up during an attack then follows the others.
func _form_squads(units: Array[GameUnit]) -> void:
	for i in range(0, units.size(), SQUAD_SIZE):
		_world.squads.form(units.slice(i, i + SQUAD_SIZE))


func _advance(unit: GameUnit, point: Vector2) -> void:
	unit.brain.give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, point))
