extends Node
## Lets armies of the same price meet on open ground and prints what is left of each side, in percent of its price.
## Headless: `godot --headless --path . res://tests/benchmarks/bench_battle.tscn`. One Aether counts as two Materials,
## because it is the scarcer of the two.

const AETHER_WORTH := 2
const LIMIT_SECONDS := 120
const SPACING := 1.6
const RANK := 8
## The middle of a field without low walls.
const FIELD := Vector2(96, 119)
## Name -> [Dominion army, Clan army].
const BATTLES := {
	"First contact": [{&"infantry": 4, &"marksman": 3}, {&"warrior": 5, &"annihilator": 1}],
	"Infantry and Warriors": [{&"infantry": 12}, {&"warrior": 11}],
	"Marksmen and Warriors": [{&"marksman": 8}, {&"warrior": 10}],
	"Tanks and Annihilators": [{&"heavy_tank": 5}, {&"annihilator": 7}],
	"First heavy units": [{&"infantry": 4, &"marksman": 4, &"heavy_tank": 2}, {&"warrior": 6, &"annihilator": 2, &"colossus": 1}],
	"Late armies": [{&"infantry": 8, &"marksman": 8, &"heavy_tank": 4}, {&"warrior": 13, &"annihilator": 4, &"colossus": 2}],
}


func _ready() -> void:
	TrialValues.apply()
	print("| Battle | Price Dominion / Clans | Left Dominion | Left Clans | Seconds |\n|---|---:|---:|---:|---:|")
	for title: String in BATTLES:
		var line := "| %s " % title
		var left := [0.0, 0.0]
		var seconds := 0.0
		var price := [0, 0]
		# Once from each side, so that the ground and the order of the ticks favour nobody.
		for swapped in [false, true]:
			var result := _fight(BATTLES[title], swapped)
			for side in 2:
				left[side] += result["left"][side] / 2.0
			price = result["price"]
			seconds += result["seconds"] / 2.0
		print(line + "| %d / %d | %d %% | %d %% | %d |" % [price[0], price[1], roundi(left[0] * 100), roundi(left[1] * 100), roundi(seconds)])
	get_tree().quit()


func _fight(armies: Array, swapped: bool) -> Dictionary:
	var world: MatchWorld = load("res://game/core/match_world.tscn").instantiate()
	add_child(world)
	world.set_physics_process(false)
	var teams := [1, 0] if swapped else [0, 1]
	world.start(load("res://content/maps/rift_basin.tres"), {teams[0]: GameIds.DOMINION, teams[1]: GameIds.CLANS}, [] as Array[int])
	var fighters := [[], []]
	var price := [0, 0]
	for side in 2:
		var direction := -1 if teams[side] == 0 else 1
		var place := 0
		for id: StringName in armies[side]:
			for i in armies[side][id]:
				var data := world.catalog.unit(id)
				var at := FIELD + Vector2(direction * (13 + place / RANK * SPACING * 2.0), (place % RANK - RANK / 2.0) * SPACING * 1.5)
				var unit := world.spawn_unit(data, teams[side], world.navigation.nearest_free(GameIds.GROUND, at))
				unit.brain.give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, FIELD - Vector2(direction * 10, 0)))
				fighters[side].append(unit)
				price[side] += _price(data)
				place += 1
	var seconds := 0
	while seconds < LIMIT_SECONDS and _left(fighters[0]) > 0.0 and _left(fighters[1]) > 0.0:
		for i in GameIds.TICKS_PER_SECOND:
			world.step()
		for side in 2:
			fighters[side] = fighters[side].filter(func(u: GameUnit) -> bool: return u.is_alive())
			for unit: GameUnit in fighters[side]:
				if unit.brain.is_idle():
					unit.brain.give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, FIELD))
		seconds += 1
	var left := [_left(fighters[0]) / price[0], _left(fighters[1]) / price[1]]
	world.free()
	return {"left": left, "price": price, "seconds": seconds}


func _price(data: UnitData) -> int:
	return data.cost_materials + data.cost_aether * AETHER_WORTH


func _left(group: Array) -> float:
	var sum := 0.0
	for unit: GameUnit in group:
		sum += _price(unit.data) * unit.health.current_health / float(unit.data.max_health)
	return sum
