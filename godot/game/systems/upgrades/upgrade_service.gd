class_name UpgradeService
extends RefCounted
## What each team has researched, and what that changes (GDD: Upgrades). ProductionService queues and pays for the
## research. Speed goes through the Cohors attributes that status effects use, so the two multiply.

signal researched(team: int, upgrade: TeamUpgradeData)

const HEALTH := &"health"
const SPEED := &"speed"
const DAMAGE := &"damage"
const STRUCTURE_DAMAGE := &"structure_damage"
const RANGE := &"range"
const ABILITY_COST := &"ability_cost"
const VALUES: Array[StringName] = [HEALTH, SPEED, DAMAGE, STRUCTURE_DAMAGE, RANGE, ABILITY_COST]
## Values that belong to the team and not to a type of unit.
const TEAM_VALUES: Array[StringName] = [ABILITY_COST]

var _world: MatchWorld
# Team -> its upgrades, in the order they were finished.
var _owned := {}
# Team -> {upgrade id: true} while one is in a queue.
var _queued := {}
# Unit id -> its factor on damage to structures. Kept after its death, for the shells still in the air.
var _structure_damage := {}
# Unit id -> how many upgrades of its team it has.
var _applied := {}


func _init(world: MatchWorld) -> void:
	_world = world
	for team in GameIds.TEAMS:
		_owned[team] = [] as Array[TeamUpgradeData]
		_queued[team] = {}
	world.unit_spawned.connect(catch_up)
	world.unit_died.connect(func(unit: GameUnit) -> void: _applied.erase(unit.entity_id))


func owns(team: int, upgrade: TeamUpgradeData) -> bool:
	return _owned[team].has(upgrade)


func is_queued(team: int, upgrade: TeamUpgradeData) -> bool:
	return _queued[team].has(upgrade.id)


func count(team: int) -> int:
	return _owned[team].size()


## Why `team` cannot start this research, apart from its cost; "" when it can.
func problem(team: int, upgrade: TeamUpgradeData) -> String:
	if owns(team, upgrade):
		return "Researched"
	return "In progress" if is_queued(team, upgrade) else ""


func set_queued(team: int, upgrade: TeamUpgradeData, value: bool) -> void:
	if value:
		_queued[team][upgrade.id] = true
	else:
		_queued[team].erase(upgrade.id)


## Gives the unit what its team has researched since it spawned or went down.
func catch_up(unit: GameUnit) -> void:
	var owned: Array[TeamUpgradeData] = _owned[unit.team]
	for i in range(_applied.get(unit.entity_id, 0), owned.size()):
		_apply(owned[i], unit)
	_applied[unit.entity_id] = owned.size()


## The research is done: every unit that can act changes now, and every other one when it spawns or gets up.
func complete(team: int, upgrade: TeamUpgradeData) -> void:
	set_queued(team, upgrade, false)
	if owns(team, upgrade):
		return
	_owned[team].append(upgrade)
	for unit in _world.units:
		if unit.team == team:
			catch_up(unit)
	researched.emit(team, upgrade)


## The product of everything `team` owns that changes `value` of a unit type, or of the team.
func factor(team: int, value: StringName, unit_id := &"") -> float:
	var product := 1.0
	for upgrade: TeamUpgradeData in _owned[team]:
		for change in upgrade.changes:
			if change["value"] == value and change["unit"] == unit_id:
				product *= change["factor"]
	return product


## The raw damage of a hit on a structure.
func against_structure(source: int, amount: int) -> int:
	return roundi(amount * _structure_damage.get(source, 1.0))


func _apply(upgrade: TeamUpgradeData, unit: GameUnit) -> void:
	for change in upgrade.changes:
		if change["unit"] != unit.data.id:
			continue
		var by: float = change["factor"]
		match change["value"]:
			HEALTH:
				# Damage taken stays taken: current health rises by as much as the maximum.
				unit.health.set_max_health(roundi(unit.health.max_health * by), DamageableComponent.MaxHealthPolicy.ADD_DIFFERENCE)
			SPEED:
				_world.abilities.multiply_speed(unit, by)
			DAMAGE:
				unit.weapon.damage = roundi(unit.weapon.damage * by)
				if unit.weapon is ProjectileAttackComponent:
					unit.weapon.projectile.damage = unit.weapon.damage
			STRUCTURE_DAMAGE:
				_structure_damage[unit.entity_id] = _structure_damage.get(unit.entity_id, 1.0) * by
			RANGE:
				unit.weapon.attack_range *= by
