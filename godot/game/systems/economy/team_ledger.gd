class_name TeamLedger
extends RefCounted
## What each team owns: resource stocks with a storage cap (Cohors EconomyModule) and supply (PopulationModule).

signal stock_changed(team: int)
signal supply_changed(team: int)

var economy := EconomyModule.new()
var population := PopulationModule.new()


func _init(supply_cap: int) -> void:
	population.set_hard_maximum(supply_cap)
	population.population_changed.connect(func(team: int, _used: int, _capacity_now: int) -> void: supply_changed.emit(team))
	for team in GameIds.TEAMS:
		economy.create_team_stock(team, 0)
	economy.stock_changed.connect(func(stock: int, _type: String, _amount: int, _delta: int) -> void:
		stock_changed.emit(economy.team_of_stock(stock)))


func amount(team: int, type: StringName) -> int:
	return economy.stock_amount(stock_of(team), type)


func capacity(team: int) -> int:
	return economy.stock_capacity(stock_of(team))


func room(team: int, type: StringName) -> int:
	return capacity(team) - amount(team, type)


## The EconomyModule stock that deliveries go into.
func stock_of(team: int) -> int:
	return economy.stock_of_team(team)


## Changes the storage cap by `delta`; what does not fit any more is lost.
func add_capacity(team: int, delta: int) -> void:
	economy.set_stock_capacity(stock_of(team), capacity(team) + delta)
	for type in GameIds.RESOURCES:
		economy.withdraw(stock_of(team), type, maxi(0, -room(team, type)))
	stock_changed.emit(team)


## Adds up to the free space and returns what was added.
func deposit(team: int, type: StringName, value: int) -> int:
	return economy.deposit(stock_of(team), type, value) if value > 0 else 0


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
			economy.withdraw(stock_of(team), type, cost[type])
	return true


## Gives back `percent` of `cost`, up to the free space.
func refund(team: int, cost: Dictionary, percent: int) -> void:
	for type: StringName in cost:
		deposit(team, type, cost[type] * percent / 100)


func supply_used(team: int) -> int:
	return population.used(team) + population.reserved(team)


func supply_capacity(team: int) -> int:
	return population.capacity(team)
