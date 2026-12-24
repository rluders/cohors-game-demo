class_name TeamLedger
extends RefCounted
## What each team owns: resource stocks with a storage cap (Cohors EconomyModule) and supply (PopulationModule).

signal stock_changed(team: int)
signal supply_changed(team: int)

# EconomyModule and PopulationModule, the Cohors C# classes. They are not global classes, so GDScript sees
# them as RefCounted.
var economy: RefCounted = preload("res://addons/cohors/dotnet/Economy/EconomyModule.cs").new()
var population: RefCounted = preload("res://addons/cohors/dotnet/Economy/PopulationModule.cs").new()
var _stocks := {}
var _capacity := {}


func _init(supply_cap: int) -> void:
	population.set_hard_maximum(supply_cap)
	population.population_changed.connect(func(team: int, _used: int, _capacity_now: int) -> void: supply_changed.emit(team))
	for team in GameIds.TEAMS:
		_capacity[team] = 0
		_stocks[team] = economy.create_stock(0)


func amount(team: int, type: StringName) -> int:
	return economy.stock_amount(_stocks[team], type)


func capacity(team: int) -> int:
	return _capacity[team]


func room(team: int, type: StringName) -> int:
	return _capacity[team] - amount(team, type)


## The EconomyModule stock that deliveries go into. It changes when the capacity does: do not keep it.
func stock_of(team: int) -> int:
	return _stocks[team]


## Changes the storage cap by `delta`; what does not fit any more is lost.
func add_capacity(team: int, delta: int) -> void:
	# An EconomyModule stock has a fixed capacity, so a new cap means a new stock with the old contents.
	var previous: int = _stocks[team]
	_capacity[team] += delta
	_stocks[team] = economy.create_stock(_capacity[team])
	for type in GameIds.RESOURCES:
		var kept := mini(economy.stock_amount(previous, type), _capacity[team])
		economy.withdraw(previous, type, economy.stock_amount(previous, type))
		economy.deposit(_stocks[team], type, kept)
	stock_changed.emit(team)


## Adds up to the free space and returns what was added.
func deposit(team: int, type: StringName, value: int) -> int:
	var added: int = economy.deposit(_stocks[team], type, value) if value > 0 else 0
	if added > 0:
		stock_changed.emit(team)
	return added


## The first resource `cost` ({type: amount}) cannot be paid with, or empty.
func missing(team: int, cost: Dictionary) -> StringName:
	for type: StringName in cost:
		if amount(team, type) < cost[type]:
			return type
	return &""


## Pays all of `cost` or nothing.
func spend(team: int, cost: Dictionary) -> bool:
	if not missing(team, cost).is_empty():
		return false
	for type: StringName in cost:
		if cost[type] > 0:
			economy.withdraw(_stocks[team], type, cost[type])
	stock_changed.emit(team)
	return true


## Gives back `percent` of `cost`, up to the free space.
func refund(team: int, cost: Dictionary, percent: int) -> void:
	for type: StringName in cost:
		deposit(team, type, cost[type] * percent / 100)


func supply_used(team: int) -> int:
	return population.used(team) + population.reserved(team)


func supply_capacity(team: int) -> int:
	return population.capacity(team)
