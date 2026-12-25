class_name TeamLedger
extends RefCounted
## What each team owns: resource stocks with a storage cap (Cohors EconomyModule) and supply (PopulationModule).

signal stock_changed(team: int)
signal supply_changed(team: int)

var economy := EconomyModule.new()
var population := PopulationModule.new()
var _stocks := {}


func _init(supply_cap: int) -> void:
	population.set_hard_maximum(supply_cap)
	population.population_changed.connect(func(team: int, _used: int, _capacity_now: int) -> void: supply_changed.emit(team))
	for team in GameIds.TEAMS:
		_stocks[team] = economy.create_stock(0)


func amount(team: int, type: StringName) -> int:
	return economy.stock_amount(_stocks[team], type)


func capacity(team: int) -> int:
	return economy.stock_capacity(_stocks[team])


func room(team: int, type: StringName) -> int:
	return capacity(team) - amount(team, type)


## The EconomyModule stock that deliveries go into.
func stock_of(team: int) -> int:
	return _stocks[team]


## Changes the storage cap by `delta`; what does not fit any more is lost.
func add_capacity(team: int, delta: int) -> void:
	economy.set_stock_capacity(_stocks[team], capacity(team) + delta)
	for type in GameIds.RESOURCES:
		economy.withdraw(_stocks[team], type, maxi(0, -room(team, type)))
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
