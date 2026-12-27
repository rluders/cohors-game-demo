class_name ContentCatalog
extends RefCounted
## Read-only access to the generated game data. Create one with load_default(); it fails loudly on broken data.

const UNITS_DIR := "res://content/units"
const BUILDINGS_DIR := "res://content/buildings"
const ABILITIES_DIR := "res://content/abilities"
const EFFECTS_DIR := "res://content/effects"
const UPGRADES_DIR := "res://content/upgrades"
const RULES := "res://content/rules.tres"
const DAMAGE_MATRIX := "res://content/combat/damage_matrix.tres"

var rules: RulesData
var damage_matrix: Resource
var _units := {}
var _buildings := {}
var _abilities := {}
var _effects := {}
var _upgrades := {}


static func load_default() -> ContentCatalog:
	var catalog := ContentCatalog.new()
	catalog.rules = load(RULES)
	catalog.damage_matrix = load(DAMAGE_MATRIX)
	catalog._units = _load_directory(UNITS_DIR)
	catalog._buildings = _load_directory(BUILDINGS_DIR)
	catalog._abilities = _load_directory(ABILITIES_DIR)
	catalog._effects = _load_directory(EFFECTS_DIR)
	catalog._upgrades = _load_directory(UPGRADES_DIR)
	for problem in catalog.problems():
		push_error("ContentCatalog: %s" % problem)
	return catalog


func unit(id: StringName) -> UnitData:
	return _units.get(id)


func building(id: StringName) -> BuildingData:
	return _buildings.get(id)


func abilities() -> Array[AbilityData]:
	var found: Array[AbilityData] = []
	found.assign(_abilities.values())
	return found


## The ability of a unit type, or null.
func ability_of(unit_id: StringName) -> AbilityData:
	for data: AbilityData in _abilities.values():
		if data.unit == unit_id:
			return data
	return null


func effect(id: StringName) -> EffectData:
	return _effects.get(id)


func upgrade(id: StringName) -> TeamUpgradeData:
	return _upgrades.get(id)


## What a building type researches.
func upgrades_at(building_id: StringName) -> Array[TeamUpgradeData]:
	var found: Array[TeamUpgradeData] = []
	found.assign(_upgrades.values().filter(func(u: TeamUpgradeData) -> bool: return u.building == building_id))
	return found


## Every unit type, always in the same order.
func units() -> Array[UnitData]:
	var found: Array[UnitData] = []
	found.assign(_units.values())
	return found


func units_of(faction: StringName) -> Array[UnitData]:
	var found: Array[UnitData] = []
	found.assign(_units.values().filter(func(u: UnitData) -> bool: return u.faction == faction))
	return found


func buildings_of(faction: StringName) -> Array[BuildingData]:
	var found: Array[BuildingData] = []
	found.assign(_buildings.values().filter(func(b: BuildingData) -> bool: return b.faction == faction))
	return found


func headquarters_of(faction: StringName) -> BuildingData:
	for data in buildings_of(faction):
		if data.is_headquarters():
			return data
	return null


func worker_of(faction: StringName) -> UnitData:
	for data in units_of(faction):
		if data.is_worker():
			return data
	return null


## The building that queues `unit_id`, or null.
func producer_of(unit_id: StringName) -> BuildingData:
	for data: BuildingData in _buildings.values():
		if data.produces.has(unit_id):
			return data
	return null


## Broken references and impossible values; empty when the data is usable.
func problems() -> PackedStringArray:
	var found := PackedStringArray()
	if rules == null or damage_matrix == null:
		found.append("rules or damage matrix missing")
		return found
	for data: UnitData in _units.values():
		if not damage_matrix.has_damage_type(data.damage_type):
			found.append("%s: unknown damage type %s" % [data.id, data.damage_type])
		if not damage_matrix.has_armor_class(data.armor_class):
			found.append("%s: unknown armor class %s" % [data.id, data.armor_class])
		if producer_of(data.id) == null:
			found.append("%s: no building produces it" % data.id)
	for data: BuildingData in _buildings.values():
		if not damage_matrix.has_armor_class(data.armor_class):
			found.append("%s: unknown armor class %s" % [data.id, data.armor_class])
		if not data.requires.is_empty() and building(data.requires) == null:
			found.append("%s: requires unknown building %s" % [data.id, data.requires])
		for unit_id in data.produces:
			if unit(unit_id) == null:
				found.append("%s: produces unknown unit %s" % [data.id, unit_id])
			elif unit(unit_id).faction != data.faction:
				found.append("%s: produces %s of another faction" % [data.id, unit_id])
	for data: AbilityData in _abilities.values():
		for effect_id: StringName in [data.effect, data.aftermath]:
			if not effect_id.is_empty() and effect(effect_id) == null:
				found.append("%s: unknown effect %s" % [data.id, effect_id])
		if unit(data.unit) == null or (data.target != AbilityData.Target.SELF and data.range <= 0.0):
			found.append("%s: unknown unit or no range" % data.id)
	for data: TeamUpgradeData in _upgrades.values():
		if building(data.building) == null or building(data.building).faction != data.faction:
			found.append("%s: researched at unknown building %s" % [data.id, data.building])
		for change in data.changes:
			var is_for_team: bool = change["value"] in UpgradeService.TEAM_VALUES
			if change["value"] not in UpgradeService.VALUES or (unit(change["unit"]) == null) != is_for_team:
				found.append("%s: impossible change %s" % [data.id, change])
	for faction in GameIds.FACTIONS:
		if headquarters_of(faction) == null or worker_of(faction) == null:
			found.append("%s: headquarters or worker missing" % faction)
	return found


# Keyed by id, in asset id order where there is one, which is the order the UI lists them.
static func _load_directory(path: String) -> Dictionary:
	var loaded: Array[Resource] = []
	for file in ResourceLoader.list_directory(path):
		if file.ends_with(".tres"):
			loaded.append(load(path.path_join(file)))
	var order := func(data: Resource) -> String: return data.asset_id if "asset_id" in data else String(data.id)
	loaded.sort_custom(func(a: Resource, b: Resource) -> bool: return order.call(a) < order.call(b))
	var by_id := {}
	for data in loaded:
		by_id[data.id] = data
	return by_id
