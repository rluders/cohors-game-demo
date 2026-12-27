extends Node
## Plays whole matches between two computer players and prints who won. Headless, one match each run, so that several
## can run at the same time: `godot --headless --path . res://tests/benchmarks/bench_balance.tscn -- <number>`.
## The number changes the match: 2n and 2n + 1 have the same start with the factions on opposite sides.
## `-- <number> easy normal` lets two levels play each other, `hard.first_attack=8` tries a value of a level, and
## `-- <number> hard hard second.first_attack=8` lets a level play against itself with another value. Four numbers in a
## row give each of the two both factions and both sides; the second one has team (number / 2 + 1) % 2.

const LIMIT_SECONDS := 30 * 60
## Each side starts with up to this much extra, drawn from the number of the match. With the same gift for both, all
## matches of a series take the same course, and a small change of a value turns all of them at once.
const LARGEST_GIFT := {GameIds.MATERIALS: 200, GameIds.AETHER: 60}


func _ready() -> void:
	var arguments := TrialValues.apply()
	var number := int(arguments[0]) if not arguments.is_empty() else 0
	var factions := {0: GameIds.DOMINION, 1: GameIds.CLANS} if number % 2 == 0 else {0: GameIds.CLANS, 1: GameIds.DOMINION}
	var world: MatchWorld = load("res://game/core/match_world.tscn").instantiate()
	add_child(world)
	# Only now: a node switches its callbacks on when it enters the tree.
	world.set_physics_process(false)
	var levels := _levels(arguments, number)
	world.start(load("res://content/maps/rift_basin.tres"), factions, [0, 1] as Array[int], levels["values"])
	var random := RandomNumberGenerator.new()
	random.seed = hash(number / 2)
	for team in GameIds.TEAMS:
		for resource: StringName in LARGEST_GIFT:
			world.ledger.deposit(team, resource, 5 * random.randi_range(0, LARGEST_GIFT[resource] / 5))
	var winner := [GameIds.NEUTRAL]
	world.match_ended.connect(func(team: int) -> void: winner[0] = team)
	var made := {}
	var lost := {}
	world.unit_spawned.connect(func(unit: GameUnit) -> void: made[unit.data.id] = made.get(unit.data.id, 0) + 1)
	world.unit_died.connect(func(unit: GameUnit) -> void: lost[unit.data.id] = lost.get(unit.data.id, 0) + 1)
	while not world.is_over and world.elapsed_seconds() < LIMIT_SECONDS:
		for i in GameIds.TICKS_PER_SECOND:
			world.step()
		await get_tree().process_frame
	var name_of := func(team: int) -> String: return String(factions[team]) if factions.has(team) else "nobody"
	if not levels["names"].is_empty():
		print("LEVEL %s" % levels["names"].get(winner[0], "nobody"))
	print("| %d | %s | %d | %d:%02d | %s | %s | %s |" % [number, name_of.call(winner[0]), winner[0],
		world.elapsed_seconds() / 60, world.elapsed_seconds() % 60, made, lost, GameIds.TEAMS.map(world.upgrades.count)])
	get_tree().quit()


# Team -> level, as names and as values; empty when no levels are given.
func _levels(arguments: PackedStringArray, number: int) -> Dictionary:
	var names := {}
	var values := {}
	var given := Array(arguments).slice(1).filter(func(a: String) -> bool: return AiLevel.NAMES.has(StringName(a)))
	if given.size() == 2:
		for team in GameIds.TEAMS:
			var place := (team + number / 2) % 2
			names[team] = given[place]
			values[team] = AiLevel.of(names[team])
			for argument in arguments:
				if argument.begins_with(names[team] + ".") or (place == 1 and argument.begins_with("second.")):
					var property := argument.get_slice(".", 1).get_slice("=", 0)
					values[team].set(property, type_convert(argument.get_slice("=", 1), typeof(values[team].get(property))))
	return {"names": names, "values": values}
