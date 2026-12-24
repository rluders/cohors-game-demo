class_name AbilityService
extends RefCounted
## Abilities and the status effects they cause (GDD: Abilities and effects). Cohors validates activations and
## owns cooldowns (AbilityRuntimeBridge) and speed modifiers (AttributeBridge); this class pays in Aether, and
## starts and ends the effects, because Cohors' effect system has no GDScript access yet.

## A unit's effect started, changed or, with null, ended.
signal effect_changed(unit: GameUnit, effect: EffectData)
## An accepted order that failed when it was carried out.
signal refused(unit: GameUnit, reason: String)

const SPEED := "movement_speed"
## Values of the Cohors enums AbilityTargetKind, ModifierOp and SourceKind, which GDScript cannot name.
const TARGET_SELF := 1
const MULTIPLY := 1
const SOURCE_ENTITY := 1
const NEVER := 9223372036854775807
## Every unit has at most one ability, so it is always in the first slot.
const SLOT := 0
const REASONS := {"CostRejected": "Not enough Aether", "OnCooldown": "Not ready"}

var _world: MatchWorld
var _runtime := AbilityRuntimeBridge.new()
var _attributes := AttributeBridge.new()
var _speed_id := -1
var _tick := 0
# Unit id -> {effect, until (tick), modifiers, next (EffectData or null), next_ticks}.
var _active := {}
# Units with an activation that is carried out in the next tick.
var _requested := {}
# Reservation id -> [team, cost], until Cohors commits or releases it.
var _reservations := {}
var _last_reservation := 0


func _init(world: MatchWorld) -> void:
	_world = world
	var error := _attributes.configure([{"id": 0, "key": SPEED, "unit": "m/s", "default": 0.0, "min": 0.0, "max": 100.0}])
	assert(error.is_empty(), error)
	_speed_id = _attributes.get_attribute_id(SPEED)
	error = world.movement.bind_attributes(_attributes, SPEED)
	assert(error.is_empty(), error)
	_runtime.set_cost_callables(_reserve, _commit, _release)
	for ability in world.catalog.abilities():
		var definition := {"id": String(ability.id), "target_kind": TARGET_SELF, "cost": ability.cost_aether,
			"cooldown_ticks": _ticks(ability.cooldown), "payload": ability}
		var registered := _runtime.register_ability(definition, _carry_out)
		assert(registered, "cannot register %s" % ability.id)


## Gives a new unit the ability of its type, if it has one.
func open(unit: GameUnit) -> void:
	var ability := of(unit)
	if ability != null:
		_runtime.grant(unit.entity_id, ability.id)


func forget(unit: GameUnit) -> void:
	_runtime.remove_owner(unit.entity_id)
	_attributes.remove_entities([unit.entity_id])
	_active.erase(unit.entity_id)
	_requested.erase(unit.entity_id)


func of(unit: GameUnit) -> AbilityData:
	return _world.catalog.ability_of(unit.data.id)


## Uses the ability of one of `units`, the first that is ready. Returns "" or why none can.
func use(units: Array[GameUnit]) -> String:
	var reason := problem(units)
	if reason.is_empty():
		var caster: GameUnit = units.filter(_is_ready)[0]
		_requested[caster.entity_id] = true
		_runtime.submit(caster.entity_id, SLOT, TARGET_SELF, EntityId.INVALID, 0.0, 0.0)
	return reason


## Why no unit of `units`, all of one type, can use its ability now; "" when one can.
func problem(units: Array[GameUnit]) -> String:
	if units.is_empty():
		return "Not available"
	if not units.any(_is_ready):
		return "Ready in %d s" % maxi(1, ceili(cooldown_of(units)))
	if not _world.ledger.missing(units[0].team, of(units[0]).cost()).is_empty():
		return REASONS["CostRejected"]
	return ""


## Seconds until the first of `units` is ready.
func cooldown_of(units: Array[GameUnit]) -> float:
	var shortest := INF
	for unit in units:
		shortest = minf(shortest, float(_runtime.get_cooldown_remaining(unit.entity_id, SLOT)) / GameIds.TICKS_PER_SECOND)
	return shortest


## The effect on `unit`, or null.
func effect_on(unit: GameUnit) -> EffectData:
	return _active[unit.entity_id]["effect"] if _active.has(unit.entity_id) else null


## How fast the unit's weapon recovers, 1 being normal.
func attack_rate(unit: GameUnit) -> float:
	var effect := effect_on(unit)
	return 1.0 / effect.attack_cooldown if effect != null else 1.0


## Once per simulation tick, before movement and combat.
func tick() -> void:
	_tick += 1
	for id: int in _active.keys():
		var entry: Dictionary = _active[id]
		if entry["until"] <= _tick:
			_end(id)
			if entry["next"] != null:
				_start(id, entry["next"], entry["next_ticks"])
			effect_changed.emit(_world.registry.resolve(id), entry["next"])
	_requested.clear()
	_runtime.tick(_tick)
	for result: Dictionary in _runtime.drain_results():
		var unit := _world.registry.resolve(result["owner"]) as GameUnit
		if unit != null and result["outcome"] != "Succeeded":
			refused.emit(unit, REASONS.get(result["outcome"], "Not possible"))


func _is_ready(unit: GameUnit) -> bool:
	return not _requested.has(unit.entity_id) and _runtime.get_cooldown_remaining(unit.entity_id, SLOT) == 0


# The effect of an activation Cohors has accepted and the ledger has paid for.
func _carry_out(id: int, _kind: int, _target: int, _x: float, _y: float, _at: int, ability: AbilityData) -> Dictionary:
	var effect := _world.catalog.effect(ability.effect)
	_end(id)
	_start(id, effect, _ticks(ability.effect_seconds), _world.catalog.effect(ability.aftermath), _ticks(ability.aftermath_seconds))
	effect_changed.emit(_world.registry.resolve(id), effect)
	return {"ok": true}


func _start(id: int, effect: EffectData, ticks: int, next: EffectData = null, next_ticks := 0) -> void:
	var modifiers := _attributes.add_modifier_batch([id], _speed_id, MULTIPLY, effect.speed, id, SOURCE_ENTITY, 0, NEVER)
	_active[id] = {"effect": effect, "until": _tick + ticks, "modifiers": modifiers, "next": next, "next_ticks": next_ticks}


func _end(id: int) -> void:
	if _active.has(id):
		_attributes.remove_modifier_batch(_active[id]["modifiers"])
		_active.erase(id)


func _reserve(id: int, _ability: String, cost: int) -> int:
	var team: int = _world.registry.resolve(id).team
	var price := {GameIds.AETHER: cost}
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


static func _ticks(seconds: float) -> int:
	return roundi(seconds * GameIds.TICKS_PER_SECOND)
