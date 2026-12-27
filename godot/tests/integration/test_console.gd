extends GdUnitTestSuite
## The developer console in the match scene, opened and used with real key events.

const FIELD := Vector2(60, 64)

var _match: Node
var _world: MatchWorld
var _overlay: MatchConsole


func before_test() -> void:
	GameSession.ai_enabled = false
	_match = load(GameSession.MATCH_SCENE).instantiate()
	add_child(_match)
	_world = _match.world
	_overlay = _match.get_node("MatchConsole")
	await _frames(5)


func after_test() -> void:
	GameSession.ai_enabled = true
	# The audio thread lets go of the ambience a moment after the match is gone. Quitting before that is a leak.
	_match.free()
	await _frames(10)


func _frames(count: int) -> void:
	for i in count:
		await get_tree().physics_frame


func _key(code: Key, character := "") -> void:
	for pressed: bool in [true, false]:
		var event := InputEventKey.new()
		event.physical_keycode = code
		event.keycode = code
		event.unicode = character.unicode_at(0) if not character.is_empty() and pressed else 0
		event.pressed = pressed
		Input.parse_input_event(event)
		await _frames(2)


func _run(line: String) -> Dictionary:
	return _overlay.console.execute(line)


func _select(entity: BaseEntity) -> void:
	_match.selection.select_ids([entity.entity_id] as Array[int])


func test_typing_reaches_only_the_console() -> void:
	var headquarters := _world.headquarters_of(0)
	_select(headquarters)
	await _frames(20)
	await _key(KEY_F3)
	assert_bool(_overlay.is_open()).is_true()
	assert_bool(_match.camera_rig.is_processing()).is_false()
	# Q would order a worker.
	await _key(KEY_Q, "q")
	assert_str(_overlay.get_input_text()).is_equal("q")
	assert_int(headquarters.production.get_count()).is_equal(0)
	await _key(KEY_ESCAPE)
	assert_bool(_overlay.is_open()).is_false()
	assert_bool(_match.camera_rig.is_processing()).is_true()
	# Escape closed the console and did not open the pause menu.
	assert_bool(get_tree().paused).is_false()


func test_the_newest_line_is_on_screen() -> void:
	await _key(KEY_F3)
	_run("help")
	_run("pop 40")
	await _frames(3)
	var output: Label = _overlay.get_node("DevConsole").find_children("*", "Label", true, false)[0]
	assert_int(output.get_line_count()).is_equal(_overlay.visible_lines)
	assert_int(output.get_visible_line_count()).is_equal(output.get_line_count())


func test_resources_and_supply() -> void:
	var before := _world.ledger.amount(0, GameIds.MATERIALS)
	assert_bool(_run("give materials 200")["ok"]).is_true()
	assert_int(_world.ledger.amount(0, GameIds.MATERIALS)).is_equal(before + 200)
	assert_bool(_run("pop 40")["ok"]).is_true()
	assert_int(_world.ledger.supply_capacity(0)).is_equal(40)


func test_spawning_at_the_mouse_and_killing() -> void:
	_overlay._camera_rig.position = _overlay._camera_rig.centering_position(Vector3(FIELD.x, 0, FIELD.y))
	await _frames(2)
	var count := _world.units.size()
	var answer := _run("spawn heavy_tank 1 2")
	assert_str(answer["output"]).starts_with("spawned 2 heavy_tank")
	assert_int(_world.units.size()).is_equal(count + 2)
	var tank: GameUnit = _world.units[-1]
	assert_int(tank.team).is_equal(1)
	assert_bool(_run("spawn heavy_tank 7")["ok"]).is_false()
	# Nothing is selected, so it hits what is at the mouse: one of the two enemies.
	assert_bool(_run("kill")["ok"]).is_true()
	assert_int(_world.units.size()).is_equal(count + 1)
	var worker: GameUnit = _world.units.filter(func(u: GameUnit) -> bool: return u.team == 0)[0]
	_select(worker)
	assert_bool(_run("kill")["ok"]).is_true()
	assert_bool(_world.units.has(worker)).is_false()
	assert_int(_world.units.size()).is_equal(count)


func test_finishing_production_and_construction() -> void:
	var headquarters := _world.headquarters_of(0)
	_world.production.enqueue(headquarters, _world.catalog.worker_of(GameIds.DOMINION))
	_select(headquarters)
	var count := _world.units.size()
	assert_bool(_run("finish")["ok"]).is_true()
	await _frames(3)
	assert_int(_world.units.size()).is_equal(count + 1)
	var site := _world.construction.place(0, _world.catalog.building(&"farm"), Vector2(33, 104))
	_select(site)
	assert_bool(_run("finish")["ok"]).is_true()
	await _frames(3)
	assert_bool(site.is_completed).is_true()
	assert_int(site.health.current_health).is_equal(site.data.max_health)


func test_time() -> void:
	_run("pause")
	var tick := _world._tick
	await _frames(5)
	assert_int(_world._tick).is_equal(tick)
	_run("step 10")
	assert_int(_world._tick).is_equal(tick + 10)
	_run("pause")
	await _frames(5)
	assert_int(_world._tick).is_greater(tick + 10)
	_run("speed 3")
	assert_float(Engine.time_scale).is_equal(3.0)
	_match.remove_child(_overlay)
	assert_float(Engine.time_scale).is_equal(1.0)
	_overlay.free()


func test_sight_and_the_end() -> void:
	_run("reveal")
	assert_bool(_world.vision.reveal_fog).is_true()
	_run("fog on")
	assert_bool(_world.vision.reveal_fog).is_false()
	_run("opponent off")
	assert_bool(_world.commanders_enabled).is_false()
	assert_bool(_run("win")["ok"]).is_true()
	assert_bool(_world.is_over).is_true()
