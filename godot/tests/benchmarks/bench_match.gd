extends Node
## Measures one simulation tick, by system, while two armies of growing size fight on Rift Basin. Headless:
## `godot --headless --path . res://tests/benchmarks/bench_match.tscn`. The budget of a tick is 33 ms.

const ARMIES: Array[int] = [25, 50, 100, 150]
const SECONDS := 20


func _ready() -> void:
	print("| Units | Mean ms | 95 %% ms | Worst ms | %s |" % " | ".join(_systems(null).keys()))
	for size in ARMIES:
		await _measure(size)
	get_tree().quit()


func _measure(size: int) -> void:
	var world: MatchWorld = load("res://game/core/match_world.tscn").instantiate()
	add_child(world)
	# Only now: a node switches its callbacks on when it enters the tree.
	world.set_physics_process(false)
	world.start(load("res://content/maps/rift_basin.tres"), {0: GameIds.DOMINION, 1: GameIds.CLANS}, [] as Array[int])
	for team in GameIds.TEAMS:
		BenchArmies.place(world, team, size)
	var systems := _systems(world)
	var spent := {}
	var ticks: Array[float] = []
	for i in SECONDS * GameIds.TICKS_PER_SECOND:
		var total := 0.0
		for system: String in systems:
			var from := Time.get_ticks_usec()
			(systems[system] as Callable).call(i)
			var took := (Time.get_ticks_usec() - from) / 1000.0
			spent[system] = spent.get(system, 0.0) + took
			total += took
		ticks.append(total)
		if i % GameIds.TICKS_PER_SECOND == 0:
			await get_tree().process_frame
	var mean: float = ticks.reduce(func(a: float, b: float) -> float: return a + b) / ticks.size()
	ticks.sort()
	var cells := PackedStringArray()
	for system: String in systems:
		cells.append("%.2f" % (spent[system] / ticks.size()))
	print("| %d | %.2f | %.2f | %.2f | %s |" % [size * 2, mean, ticks[int(ticks.size() * 0.95)], ticks[-1], " | ".join(cells)])
	world.queue_free()
	await get_tree().process_frame


# The steps of MatchWorld.step(), one by one, in its order.
func _systems(world: MatchWorld) -> Dictionary:
	return {
		"Vision": func(i: int) -> void:
			if i % MatchWorld.VISION_TICKS == 0:
				world.vision.step_backend(),
		"Orders": func(_i: int) -> void:
			for unit: GameUnit in world.units.duplicate():
				if unit.is_alive():
					unit.brain.tick(),
		"Abilities": func(_i: int) -> void: world.abilities.tick(),
		"Movement": func(_i: int) -> void: world.movement.step(1.0 / GameIds.TICKS_PER_SECOND),
		"Combat": func(_i: int) -> void: world.combat.tick(world.units, world.buildings),
		"Work": func(_i: int) -> void:
			world.harvest.tick()
			world.construction.tick()
			world.production.tick(world.buildings)
			world.rift_site.tick(world.units),
	}
