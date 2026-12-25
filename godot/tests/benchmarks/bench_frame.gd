extends Node
## Measures whole frames of a running match with the interface, effects and fog, while two armies fight in view.
## Needs a window: `godot --path . --disable-vsync --resolution 1920x1080 res://tests/benchmarks/bench_frame.tscn`.

const ARMIES: Array[int] = [25, 50, 100]
const WARM_UP_FRAMES := 60
const SECONDS := 8.0
## The desktop holds back a window nobody can see (a locked or dark screen) for a second at a time. Such frames
## say nothing about the game and are left out.
const HELD_BACK_MS := 900.0


func _ready() -> void:
	GameSession.ai_enabled = false
	print("| Units | Frames/s | Mean ms | 95 % ms | Worst ms | Slowest tick ms | GPU ms | Draw calls | Nodes |")
	for size in ARMIES:
		await _measure(size)
	get_tree().quit()


func _measure(size: int) -> void:
	var game: Node = load(GameSession.MATCH_SCENE).instantiate()
	add_child(game)
	var world: MatchWorld = game.world
	for team in GameIds.TEAMS:
		BenchArmies.place(world, team, size)
	var site := world.map.rift_site
	game.camera_rig.center_on(Vector3(site.x, 0, site.y))
	var viewport := get_viewport().get_viewport_rid()
	RenderingServer.viewport_set_measure_render_time(viewport, true)
	for i in WARM_UP_FRAMES:
		await get_tree().process_frame
	var frames: Array[float] = []
	var slowest_tick := 0.0
	var gpu := 0.0
	var calls := 0.0
	var until := Time.get_ticks_usec() + int(SECONDS * 1e6)
	var last := Time.get_ticks_usec()
	while last < until:
		await get_tree().process_frame
		var now := Time.get_ticks_usec()
		var took := (now - last) / 1000.0
		last = now
		if took > HELD_BACK_MS:
			continue
		frames.append(took)
		slowest_tick = maxf(slowest_tick, Performance.get_monitor(Performance.TIME_PHYSICS_PROCESS) * 1000.0)
		gpu += RenderingServer.viewport_get_measured_render_time_gpu(viewport)
		calls += Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)
	var count := frames.size()
	var mean: float = frames.reduce(func(a: float, b: float) -> float: return a + b) / count
	frames.sort()
	print("| %d | %.0f | %.2f | %.2f | %.2f | %.2f | %.2f | %.0f | %d |" % [size * 2, 1000.0 / mean, mean,
		frames[int(count * 0.95)], frames[-1], slowest_tick, gpu / count, calls / count,
		Performance.get_monitor(Performance.OBJECT_NODE_COUNT)])
	game.queue_free()
	await get_tree().process_frame
