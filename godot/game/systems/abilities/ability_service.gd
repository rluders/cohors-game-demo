class_name AbilityService
extends RefCounted
## Abilities and the status effects they cause (GDD: Abilities and effects). Cohors validates activations and
## owns cooldowns (AbilityRuntimeBridge), effect times (StatusEffectBridge) and speed modifiers (AttributeBridge).
## This class pays in Aether, aims, deals the damage, starts the aftermath, and changes the weapon cooldown and the
## damage taken while an effect lasts.

## A unit's effect started, changed or, with null, ended.
signal effect_changed(unit: GameUnit, effect: EffectData)
## An accepted order that failed when it was carried out.
signal refused(unit: GameUnit, reason: String)
## An ability had its effect. `target` is null for one that is aimed at the ground.
signal used(unit: GameUnit, ability: AbilityData, target: GameUnit, point: Vector2)

const SPEED := "movement_speed"
## Values of the Cohors enums AbilityTargetKind, ModifierOp and SourceKind, which GDScript cannot name.
const TARGET_KINDS := {AbilityData.Target.SELF: 1, AbilityData.Target.UNIT: 2, AbilityData.Target.VEHICLE: 2, AbilityData.Target.POINT: 3}
const MULTIPLY := 1
const SOURCE_ENTITY := 1
## LineOfFireOutcome.Clear.
const LINE_CLEAR := 0
const AFTERMATH := "/aftermath"
## Every unit has at most one ability, so it is always in the first slot.
const SLOT := 0
const REASONS := {"CostRejected": "Not enough Aether", "OnCooldown": "Not ready"}
## Sight around a revealed target, and how high above it: over every ridge.
const SPOTTER_SIGHT := 3.0
const SPOTTER_HEIGHT := 12.0

var _world: MatchWorld
var _runtime := AbilityRuntimeBridge.new()
var _attributes := AttributeBridge.new()
var _effects := StatusEffectBridge.new()
var _tick := 0
# Id of a Cohors effect -> its EffectData. An ability has two: its own id, and that with AFTERMATH behind it.
var _data_of := {}
# Units with an activation that is carried out in the next tick.
var _requested := {}
# Reservation id -> [team, cost], until Cohors commits or releases it.
var _reservations := {}
var _last_reservation := 0
# Accepted activations, carried out after the Cohors tick: a kill in the middle of it would change its owners.
var _accepted: Array[Dictionary] = []
# "target id/team" -> the Spotter over it.
var _spotters := {}
# Effect id -> the damage matrix with what it adds.
var _matrices := {}


## Sees for a team that has no unit there. Cohors has no way to reveal a place or an entity for some time
## (see the capability map).
class Spotter extends Node3D:
	var team: int
	var sight_range := SPOTTER_SIGHT
	var target: GameUnit
	var until: int


	# The minimap draws every entity a team sees; this one is not one.
	func get_team_color() -> Color:
		return Color.TRANSPARENT


func _init(world: MatchWorld) -> void:
	_world = world
	var error := _attributes.configure([{"id": 0, "key": SPEED, "unit": "m/s", "default": 0.0, "min": 0.0, "max": 100.0}])
	assert(error.is_empty(), error)
	error = world.movement.bind_attributes(_attributes, SPEED)
	assert(error.is_empty(), error)
	error = _effects.configure(_attributes)
	assert(error.is_empty(), error)
	_effects.effect_started.connect(func(effect: Dictionary) -> void: _refresh(effect["target"]))
	_effects.effect_ended.connect(_on_effect_ended)
	_runtime.set_cost_callables(_reserve, _commit, _release)
	for ability in world.catalog.abilities():
		var definition := {"id": String(ability.id), "target_kind": TARGET_KINDS[ability.target], "cost": ability.cost_aether,
			"range": ability.range, "target_layers": world.catalog.unit(ability.unit).target_layers, "cooldown_ticks": _ticks(ability.cooldown), "payload": ability}
		var registered := _runtime.register_ability(definition, _accept)
		assert(registered, "cannot register %s" % ability.id)
		if not ability.effect.is_empty():
			_register_effect(ability.id, ability.effect, ability.effect_seconds)
		if not ability.aftermath.is_empty():
			_register_effect(ability.id + AFTERMATH, ability.aftermath, ability.aftermath_seconds)


## Gives a new unit the ability of its type, if it has one.
func open(unit: GameUnit) -> void:
	var ability := of(unit)
	if ability != null:
		_runtime.grant(unit.entity_id, ability.id)


## Multiplies the speed of a unit for the rest of its life.
func multiply_speed(unit: GameUnit, by: float) -> void:
	var added := _attributes.add_modifier_batch([unit.entity_id], _attributes.get_attribute_id(SPEED), MULTIPLY, by, unit.entity_id, SOURCE_ENTITY, 0, -1)
	assert(added.size() == 1, _attributes.get_last_error())


## What the ability of `unit` costs its team now. A discount rounds up.
func cost_of(unit: GameUnit) -> Dictionary:
	return _price(unit.team, of(unit).cost_aether)


## Keeps the effect `id` on every unit whose suppression in `field` has reached `enter`, until it falls to `exit`.
func hold_while(field: SuppressionBridge, id: StringName, enter: float, exit: float) -> void:
	_register_effect(id, id, 0.0)
	field.set_status_effects(_effects)
	field.add_threshold(id, enter, exit, id)


## Takes the ability away from a unit that went down, with what it has just asked for; open() gives it back.
func close(unit: GameUnit) -> void:
	_runtime.remove_owner(unit.entity_id)
	_requested.erase(unit.entity_id)


func forget(unit: GameUnit) -> void:
	close(unit)
	_effects.entities_destroyed([unit.entity_id])
	_attributes.remove_entities([unit.entity_id])


func of(unit: GameUnit) -> AbilityData:
	return _world.catalog.ability_of(unit.data.id)


## Uses the ability of one of `units`: the ready one nearest to its target, or the first ready one when it needs no
## target. That unit moves into range first. Returns "" or why it cannot.
func use(units: Array[GameUnit], target: GameUnit = null, point := Vector2.INF) -> String:
	var reason := problem(units)
	if not reason.is_empty():
		return reason
	var ability := of(units[0])
	var ready := units.filter(_is_ready)
	if ability.target == AbilityData.Target.SELF:
		cast(ready[0], null, Vector2.ZERO)
		return ""
	reason = aim_problem(ability, units[0].team, target, point)
	if reason.is_empty():
		var goal := target.ground() if target != null else point
		var caster: GameUnit = ready[0]
		for unit: GameUnit in ready:
			if unit.ground().distance_to(goal) < caster.ground().distance_to(goal):
				caster = unit
		caster.brain.interject(UnitOrder.ability(target, goal))
	return reason


## Why `team` cannot aim `ability` there; "" when it can.
func aim_problem(ability: AbilityData, team: int, target: GameUnit, point: Vector2) -> String:
	if ability.target == AbilityData.Target.POINT:
		return "" if point.is_finite() and _world.map.bounds().has_point(point) else "Needs a place on the map"
	var wanted := "vehicle" if ability.target == AbilityData.Target.VEHICLE else "unit"
	if target == null or target.team == team or not target.is_alive() or not _world.is_visible_to(team, target):
		return "Needs a visible enemy %s" % wanted
	if ability.target == AbilityData.Target.VEHICLE and target.data.kind != UnitData.Kind.VEHICLE:
		return "Works on vehicles only"
	if not TargetLayers.accepts(_world.catalog.unit(ability.unit).target_layers, target.get_target_layer()):
		return "Cannot reach that target"
	return ""


## True when `unit` can use its ability on the target or point from where it stands.
func reaches(unit: GameUnit, target: GameUnit, point: Vector2) -> bool:
	var ability := of(unit)
	if unit.ground().distance_to(point) > ability.range:
		return false
	var end := target.global_position if target != null else Vector3(point.x, 0, point.y)
	return not ability.needs_line or _world.navigation.line_of_fire.query_batch([unit.global_position], [end])[0] == LINE_CLEAR


## Asks Cohors for the activation, which it accepts or refuses in the next ability step.
func cast(unit: GameUnit, target: GameUnit, point: Vector2) -> void:
	_requested[unit.entity_id] = true
	_runtime.submit(unit.entity_id, SLOT, TARGET_KINDS[of(unit).target], target.entity_id if target != null else EntityId.INVALID, point.x, point.y)


## Why no unit of `units`, all of one type, can use its ability now; "" when one can.
func problem(units: Array[GameUnit]) -> String:
	if units.is_empty():
		return "Not available"
	if not units.any(_is_ready):
		var wait := cooldown_of(units)
		return "Ready in %d s" % ceili(wait) if wait > 0.0 else "Already on its way"
	if not _world.ledger.missing(units[0].team, cost_of(units[0])).is_empty():
		return REASONS["CostRejected"]
	return ""


## Seconds until the first of `units` is ready.
func cooldown_of(units: Array[GameUnit]) -> float:
	var shortest := INF
	for unit in units:
		shortest = minf(shortest, float(_runtime.get_cooldown_remaining(unit.entity_id, SLOT)) / GameIds.TICKS_PER_SECOND)
	return shortest


## The latest effect on `unit`, or null.
func effect_on(unit: GameUnit) -> EffectData:
	var active := effects_on(unit)
	return active[-1] if not active.is_empty() else null


## Every effect on `unit`, the latest last.
func effects_on(unit: GameUnit) -> Array[EffectData]:
	var found: Array[EffectData] = []
	for active in _effects.get_effects(unit.entity_id):
		found.append(_data_of[active["effect"]])
	return found


## Once per simulation tick, before movement and combat.
func tick() -> void:
	_tick += 1
	_effects.tick(_tick)
	if not _requested.is_empty():
		_publish_targets()
	_requested.clear()
	_runtime.tick(_tick)
	for activation in _accepted:
		_carry_out(activation)
	_accepted.clear()
	_move_spotters()
	for result: Dictionary in _runtime.drain_results():
		var unit := _world.registry.resolve(result["owner"]) as GameUnit
		if unit != null and result["outcome"] != "Succeeded":
			refused.emit(unit, REASONS.get(result["outcome"], "Not possible"))


func _is_ready(unit: GameUnit) -> bool:
	var is_on_its_way := unit.brain.order != null and unit.brain.order.type == UnitOrder.Type.ABILITY
	return not is_on_its_way and not _requested.has(unit.entity_id) and _runtime.get_cooldown_remaining(unit.entity_id, SLOT) == 0


func _publish_targets() -> void:
	var ids := PackedInt64Array()
	var states := PackedFloat32Array()
	for unit in _world.units:
		var at := unit.global_position
		ids.append(unit.entity_id)
		states.append_array([at.x, at.z, at.y, unit.team, float(unit.is_alive()), unit.get_target_layer()])
	_runtime.set_target_states(ids, states)


# Cohors has accepted the activation and the ledger has paid for it.
func _accept(id: int, _kind: int, target: int, x: float, y: float, _at: int, ability: AbilityData) -> Dictionary:
	_accepted.append({"caster": id, "target": target, "point": Vector2(x, y), "ability": ability})
	return {"ok": true}


func _carry_out(activation: Dictionary) -> void:
	var ability: AbilityData = activation["ability"]
	var caster := _world.registry.resolve(activation["caster"]) as GameUnit
	var target := _world.registry.resolve(activation["target"]) as GameUnit
	if caster == null or not caster.is_alive():
		return
	var victims: Array[BaseEntity] = []
	match ability.target:
		AbilityData.Target.SELF:
			victims.append(caster)
		AbilityData.Target.POINT:
			victims = _hostile_around(activation["point"], ability.radius, caster)
		_:
			if target != null and target.is_alive():
				victims.append(target)
	used.emit(caster, ability, target, target.ground() if target != null else activation["point"])
	for victim in victims:
		if victim is GameBuilding and ability.building_damage > 0:
			_world.combat.hit(victim, ability.building_damage, caster.entity_id, ability.building_damage_type)
		elif victim is GameUnit and ability.unit_damage > 0:
			_world.combat.hit(victim, ability.unit_damage, caster.entity_id, ability.unit_damage_type)
		if victim is GameUnit and victim.is_alive():
			if not ability.effect.is_empty():
				_effects.apply(ability.id, victim.entity_id, caster.entity_id)
			if ability.reveal_seconds > 0.0:
				_reveal(victim, caster.team, ability.reveal_seconds)


# Buildings are reached at their edge, units at their centre.
func _hostile_around(point: Vector2, radius: float, caster: GameUnit) -> Array[BaseEntity]:
	var found: Array[BaseEntity] = []
	for unit in _world.units:
		if unit.team != caster.team and unit.is_alive() and unit.ground().distance_to(point) <= radius \
				and TargetLayers.accepts(caster.data.target_layers, unit.get_target_layer()):
			found.append(unit)
	for building in _world.buildings:
		if building.team != caster.team and building.is_alive() and NavigationService.distance_to(building.footprint(), point) <= radius:
			found.append(building)
	return found


func _reveal(target: GameUnit, team: int, seconds: float) -> void:
	var key := "%d/%d" % [target.entity_id, team]
	if not _spotters.has(key):
		var spotter := Spotter.new()
		spotter.team = team
		spotter.target = target
		_world.entities_root.add_child(spotter)
		_world.registry.register(spotter)
		_spotters[key] = spotter
	_spotters[key].until = _tick + _ticks(seconds)


func _move_spotters() -> void:
	for key: String in _spotters.keys():
		var spotter: Spotter = _spotters[key]
		if _tick < spotter.until and is_instance_valid(spotter.target) and spotter.target.is_alive():
			spotter.position = spotter.target.position + Vector3(0, SPOTTER_HEIGHT, 0)
			continue
		_spotters.erase(key)
		var id := _world.registry.register(spotter)
		_world.memory.forget(id)
		_world.registry.unregister(id)
		spotter.queue_free()


func _register_effect(id: String, effect_id: StringName, seconds: float) -> void:
	var effect := _world.catalog.effect(effect_id)
	var definition := StatusEffectData.new()
	definition.Id = id
	definition.DurationTicks = _ticks(seconds)
	definition.Stacking = "replace"
	definition.Modifiers = [{"attribute": SPEED, "op": MULTIPLY, "value": effect.speed}]
	var error := _effects.register_effect(definition)
	assert(error.is_empty(), error)
	_data_of[id] = effect


func _on_effect_ended(effect: Dictionary, reason: String) -> void:
	if reason == "TargetDestroyed":
		return
	if reason == "Expired" and _data_of.has(effect["effect"] + AFTERMATH):
		_effects.apply(effect["effect"] + AFTERMATH, effect["target"], effect["source"])
	else:
		_refresh(effect["target"])


# Brings the weapon, the armor and the marker of a unit in line with the effects on it. The weapon keeps its running
# cooldown, in proportion.
func _refresh(id: int) -> void:
	var unit := _world.registry.resolve(id) as GameUnit
	if unit == null:
		return
	var cooldown := unit.data.cooldown
	var matrix := _world.catalog.damage_matrix
	for effect in effects_on(unit):
		cooldown *= effect.attack_cooldown
		if effect.damage_taken != 1.0:
			matrix = _matrix_with(effect)
	unit.weapon.cooldown = cooldown
	if unit.health.damage_types != matrix:
		unit.health.damage_types = matrix
	effect_changed.emit(unit, effect_on(unit))


# The damage matrix with the row of one damage type multiplied, so that a hit is still rounded once.
func _matrix_with(effect: EffectData) -> Resource:
	if not _matrices.has(effect.id):
		var matrix: Resource = _world.catalog.damage_matrix.duplicate()
		var cells: PackedFloat32Array = matrix.Multipliers
		var columns: int = matrix.ArmorClasses.size()
		var row: int = matrix.DamageTypes.find(String(effect.damage_taken_type))
		for column in columns:
			cells[row * columns + column] *= effect.damage_taken
		matrix.Multipliers = cells
		_matrices[effect.id] = matrix
	return _matrices[effect.id]


func _reserve(id: int, _ability: String, cost: int) -> int:
	var team: int = _world.registry.resolve(id).team
	var price := _price(team, cost)
	if not _world.ledger.spend(team, price):
		return 0
	_last_reservation += 1
	_reservations[_last_reservation] = [team, price]
	return _last_reservation


func _commit(reservation: int) -> void:
	_reservations.erase(reservation)


func _release(reservation: int) -> void:
	_world.ledger.refund(_reservations[reservation][0], _reservations[reservation][1], 100)
	_reservations.erase(reservation)


func _price(team: int, aether: int) -> Dictionary:
	# The small step back keeps an exact product from rounding up to the next number.
	return {GameIds.AETHER: ceili(aether * _world.upgrades.factor(team, UpgradeService.ABILITY_COST) - 0.001)}


static func _ticks(seconds: float) -> int:
	return roundi(seconds * GameIds.TICKS_PER_SECOND)
