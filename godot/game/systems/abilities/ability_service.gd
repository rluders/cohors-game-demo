class_name AbilityService
extends RefCounted
## Abilities and the status effects they cause (GDD: Abilities and effects). Cohors validates activations and
## owns cooldowns (AbilityRuntimeBridge), effect times (StatusEffectBridge) and speed modifiers (AttributeBridge).
## This class pays in Aether, starts the aftermath, and changes the weapon cooldown while an effect lasts.

## A unit's effect started, changed or, with null, ended.
signal effect_changed(unit: GameUnit, effect: EffectData)
## An accepted order that failed when it was carried out.
signal refused(unit: GameUnit, reason: String)

const SPEED := "movement_speed"
## Values of the Cohors enums AbilityTargetKind, ModifierOp and SourceKind, which GDScript cannot name.
const TARGET_SELF := 1
const MULTIPLY := 1
const SOURCE_ENTITY := 1
const AFTERMATH := "/aftermath"
## Every unit has at most one ability, so it is always in the first slot.
const SLOT := 0
const REASONS := {"CostRejected": "Not enough Aether", "OnCooldown": "Not ready"}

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


func _init(world: MatchWorld) -> void:
	_world = world
	var error := _attributes.configure([{"id": 0, "key": SPEED, "unit": "m/s", "default": 0.0, "min": 0.0, "max": 100.0}])
	assert(error.is_empty(), error)
	error = world.movement.bind_attributes(_attributes, SPEED)
	assert(error.is_empty(), error)
	error = _effects.configure(_attributes)
	assert(error.is_empty(), error)
	_effects.effect_started.connect(func(effect: Dictionary) -> void: _show(effect["target"], _data_of[effect["effect"]]))
	_effects.effect_ended.connect(_on_effect_ended)
	_runtime.set_cost_callables(_reserve, _commit, _release)
	for ability in world.catalog.abilities():
		var definition := {"id": String(ability.id), "target_kind": TARGET_SELF, "cost": ability.cost_aether,
			"cooldown_ticks": _ticks(ability.cooldown), "payload": ability}
		var registered := _runtime.register_ability(definition, _carry_out)
		assert(registered, "cannot register %s" % ability.id)
		_register_effect(ability.id, ability.effect, ability.effect_seconds)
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


func forget(unit: GameUnit) -> void:
	_runtime.remove_owner(unit.entity_id)
	_effects.entities_destroyed([unit.entity_id])
	_attributes.remove_entities([unit.entity_id])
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
	if not _world.ledger.missing(units[0].team, cost_of(units[0])).is_empty():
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
	var active := _effects.get_effects(unit.entity_id)
	return _data_of[active[0]["effect"]] if not active.is_empty() else null


## Once per simulation tick, before movement and combat.
func tick() -> void:
	_tick += 1
	_effects.tick(_tick)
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
	for active in _effects.get_effects(id):
		_effects.remove(active["instance"])
	_effects.apply(ability.id, id, id)
	return {"ok": true}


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
		_show(effect["target"], null)


# The weapon keeps its running cooldown, in proportion.
func _show(id: int, effect: EffectData) -> void:
	var unit: GameUnit = _world.registry.resolve(id)
	unit.weapon.cooldown = unit.data.cooldown * (effect.attack_cooldown if effect != null else 1.0)
	effect_changed.emit(unit, effect)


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
