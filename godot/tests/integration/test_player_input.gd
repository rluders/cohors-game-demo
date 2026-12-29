extends GdUnitTestSuite
## The match scene driven by real input events: mouse and keys to selection, orders, placement and pause.

const SELECT := MOUSE_BUTTON_LEFT
const COMMAND := MOUSE_BUTTON_RIGHT
# Longer than the HUD refresh, in frames.
const SETTLE := 20

var _match: Node
var _world: MatchWorld


func before_test() -> void:
	GameSession.ai_enabled = false
	_match = auto_free(load(GameSession.MATCH_SCENE).instantiate())
	add_child(_match)
	_world = _match.world
	await _frames(SETTLE)


func after_test() -> void:
	GameSession.ai_enabled = true
	get_tree().paused = false


func _frames(count: int) -> void:
	for i in count:
		await get_tree().physics_frame


func _screen(point: Vector3) -> Vector2:
	return _match.camera_rig.camera.unproject_position(point)


func _move(at: Vector2) -> void:
	var event := InputEventMouseMotion.new()
	event.position = get_tree().root.get_final_transform() * at
	event.global_position = event.position
	Input.parse_input_event(event)
	await _frames(3)


func _click(at: Vector2, button: MouseButton) -> void:
	await _move(at)
	for pressed: bool in [true, false]:
		var event := InputEventMouseButton.new()
		event.position = get_tree().root.get_final_transform() * at
		event.global_position = event.position
		event.button_index = button
		event.pressed = pressed
		Input.parse_input_event(event)
		await _frames(3)


func _key(code: Key) -> void:
	for pressed: bool in [true, false]:
		var event := InputEventKey.new()
		event.physical_keycode = code
		event.keycode = code
		event.pressed = pressed
		Input.parse_input_event(event)
		await _frames(3)


func test_selecting_and_producing() -> void:
	var headquarters := _world.headquarters_of(0)
	await _click(_screen(headquarters.global_position + Vector3(0, 2, 0)), SELECT)
	assert_array(_match.selection.get_selected_ids()).is_equal([headquarters.entity_id])
	await _frames(SETTLE)
	await _key(KEY_Q)
	assert_int(headquarters.production.get_count()).is_equal(1)


func test_ordering_and_building() -> void:
	var camera_at: Vector3 = _match.camera_rig.position
	var worker: GameUnit = _world.units.filter(func(u: GameUnit) -> bool: return u.team == 0)[0]
	worker.brain.stop()
	await _frames(5)
	await _click(_screen(worker.global_position + Vector3(0, 1, 0)), SELECT)
	assert_array(_match.selection.get_selected_ids()).is_equal([worker.entity_id])
	await _click(_screen(Vector3(33, 0, 96)), COMMAND)
	assert_int(worker.brain.order.type).is_equal(UnitOrder.Type.MOVE)
	assert_float(worker.brain.order.point.distance_to(Vector2(33, 96))).is_less(0.5)
	await _frames(SETTLE)
	# The second slot of a worker's card is the Farm.
	await _key(KEY_W)
	assert_bool(_match.placement.is_active()).is_true()
	await _click(_screen(Vector3(33, 0, 104)), SELECT)
	assert_bool(_match.placement.is_active()).is_false()
	var sites := _world.buildings.filter(func(b: GameBuilding) -> bool: return b.data.id == &"farm")
	assert_int(sites.size()).is_equal(1)
	assert_object(worker.brain.order.target).is_same(sites[0])
	assert_array(_match.selection.get_selected_ids()).is_equal([worker.entity_id])
	# Nothing of this was near a screen edge.
	assert_vector(_match.camera_rig.position).is_equal_approx(camera_at, Vector3.ONE * 0.01)


func test_order_buttons() -> void:
	var worker: GameUnit = _world.units.filter(func(u: GameUnit) -> bool: return u.team == 0)[0]
	worker.brain.stop()
	await _click(_screen(worker.global_position + Vector3(0, 1, 0)), SELECT)
	await _frames(SETTLE)
	var button: SlotButton = _match.hud._card.slot(CommandCard.FIRST_ORDER_SLOT)
	await _click(button.get_global_rect().get_center(), SELECT)
	# The click on the ground is the destination: it gives the order and keeps the selection.
	await _click(_screen(Vector3(33, 0, 96)), SELECT)
	assert_int(worker.brain.order.type).is_equal(UnitOrder.Type.ATTACK_MOVE)
	assert_float(worker.brain.order.point.distance_to(Vector2(33, 96))).is_less(0.5)
	assert_array(_match.selection.get_selected_ids()).is_equal([worker.entity_id])
	await _click(_match.hud._card.slot(CommandCard.FIRST_ORDER_SLOT + 1).get_global_rect().get_center(), SELECT)
	assert_object(worker.brain.order).is_null()
	assert_array(_match.selection.get_selected_ids()).is_equal([worker.entity_id])


func test_ability_key() -> void:
	_world.ledger.deposit(GameIds.PLAYER, GameIds.AETHER, 100)
	var tank := _world.spawn_unit(_world.catalog.unit(&"heavy_tank"), GameIds.PLAYER, _world.navigation.nearest_free(&"ground", Vector2(40, 100), 90.0))
	await _frames(2)
	_match.selection.select_ids([tank.entity_id] as Array[int])
	await _frames(2)
	var before := _world.ledger.amount(GameIds.PLAYER, GameIds.AETHER)
	await _key(KEY_Q)
	await _frames(10)
	assert_str(_world.abilities.effect_on(tank).id).is_equal("overdrive")
	assert_int(_world.ledger.amount(GameIds.PLAYER, GameIds.AETHER)).is_equal(before - 25)


func test_an_ability_waits_for_the_click_on_its_target() -> void:
	_world.ledger.deposit(GameIds.PLAYER, GameIds.AETHER, 100)
	var marksman := _world.spawn_unit(_world.catalog.unit(&"marksman"), GameIds.PLAYER, Vector2(33, 98))
	var target := _world.spawn_unit(_world.catalog.unit(&"heavy_tank"), GameIds.ENEMY, Vector2(31, 104))
	target.weapon.damage = 0
	target.weapon.projectile.damage = 0
	marksman.weapon.damage = 0
	await _frames(5)
	_match.selection.select_ids([marksman.entity_id] as Array[int])
	await _frames(SETTLE)
	await _key(KEY_Q)
	assert_bool(_match._cursor.is_targeting).is_true()
	assert_int(_world.ledger.amount(GameIds.PLAYER, GameIds.AETHER)).is_equal(100)
	await _click(_screen(target.global_position + Vector3(0, 1, 0)), SELECT)
	await _frames(10)
	assert_bool(_match._cursor.is_targeting).is_false()
	assert_str(_world.abilities.effect_on(target).id).is_equal("marked")
	assert_array(_match.selection.get_selected_ids()).is_equal([marksman.entity_id])


func test_aiming_can_miss_and_be_cancelled() -> void:
	_world.ledger.deposit(GameIds.PLAYER, GameIds.AETHER, 100)
	var marksman := _world.spawn_unit(_world.catalog.unit(&"marksman"), GameIds.PLAYER, Vector2(33, 98))
	await _frames(5)
	_match.selection.select_ids([marksman.entity_id] as Array[int])
	await _frames(SETTLE)
	var ground := _screen(Vector3(33, 0, 104))
	await _key(KEY_Q)
	await _click(ground, SELECT)
	assert_bool(_match._cursor.is_targeting).is_false()
	assert_str(_match.hud._alert.text).contains("Needs a visible enemy")
	assert_int(_world.ledger.amount(GameIds.PLAYER, GameIds.AETHER)).is_equal(100)
	# Escape ends the aiming and does not open the menu.
	_match._on_order_pressed(Command.ATTACK_MOVE)
	assert_bool(_match._cursor.is_targeting).is_true()
	await _key(KEY_ESCAPE)
	assert_bool(_match._cursor.is_targeting).is_false()
	assert_bool(get_tree().paused).is_false()
	_match._on_order_pressed(Command.ATTACK_MOVE)
	await _click(ground, SELECT)
	await _frames(3)
	assert_int(marksman.brain.order.type).is_equal(UnitOrder.Type.ATTACK_MOVE)
	assert_array(_match.selection.get_selected_ids()).is_equal([marksman.entity_id])


func test_a_changed_key_works_and_changes_places() -> void:
	Settings.file = "user://test_settings.cfg"
	var marine := _world.spawn_unit(_world.catalog.unit(&"infantry"), GameIds.PLAYER, Vector2(33, 98))
	await _frames(5)
	_match.selection.select_ids([marine.entity_id] as Array[int])
	assert_bool(Settings.bind(&"stop_units", KEY_ESCAPE)).is_false()
	assert_bool(Settings.bind(&"stop_units", KEY_H)).is_true()
	assert_int(Settings.key_of(&"hold_position")).is_equal(KEY_S)
	marine.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, Vector2(50, 98)))
	await _frames(SETTLE)
	await _key(KEY_H)
	assert_bool(marine.brain.is_idle()).is_true()
	Settings.step(&"scroll_speed", 1)
	Settings._values = Settings.DEFAULTS.duplicate()
	Settings._set_key(&"stop_units", KEY_S)
	Settings.load_file()
	assert_int(Settings.key_of(&"stop_units")).is_equal(KEY_H)
	assert_int(Settings.value(&"scroll_speed")).is_equal(150)
	Settings.reset()
	assert_int(Settings.key_of(&"stop_units")).is_equal(KEY_S)
	DirAccess.remove_absolute(ProjectSettings.globalize_path(Settings.file))
	Settings.file = Settings.FILE


func test_the_settings_open_over_the_paused_match() -> void:
	_match.hud.toggle_pause()
	var panel := SettingsPanel.new()
	_match.hud.add_child(panel)
	await _frames(3)
	await _key(KEY_ESCAPE)
	assert_bool(is_instance_valid(panel)).is_false()
	assert_bool(get_tree().paused).is_true()


func test_a_saved_group_is_shown_and_a_click_recalls_it() -> void:
	var units: Array[GameUnit] = []
	var ids: Array[int] = []
	for i in 3:
		units.append(_world.spawn_unit(_world.catalog.unit(&"infantry"), GameIds.PLAYER, Vector2(33, 98 + 2 * i)))
		ids.append(units[i].entity_id)
	_match.selection.select_ids(ids)
	_match.selection.save_control_group(3)
	await _frames(SETTLE)
	var slot: SlotButton = _match.hud._groups._slots[3]
	assert_bool(slot.is_visible_in_tree()).is_true()
	assert_bool(_match.hud._groups._slots[4].visible).is_false()
	MatchFixture.kill(units[0])
	await _frames(SETTLE)
	assert_str(slot._count.text).is_equal("×2")
	_match.selection.clear_selection()
	await _click(slot.get_global_rect().get_center(), SELECT)
	assert_array(_match.selection.get_selected_ids()).contains_exactly_in_any_order([units[1].entity_id, units[2].entity_id])


func test_pausing() -> void:
	await _key(KEY_ESCAPE)
	assert_bool(get_tree().paused).is_true()
	await _key(KEY_ESCAPE)
	assert_bool(get_tree().paused).is_false()


func test_units_look_where_they_walk() -> void:
	var start: Vector2 = _world.map.starts[0] + Vector2(18, 14)
	var unit := _world.spawn_unit(_world.catalog.unit(&"infantry"), GameIds.PLAYER, start)
	await _frames(SETTLE)
	unit.go_to(start + Vector2(12, 0))
	await _frames(90)
	assert_float(unit.ground().x).is_greater(start.x + 2.0)
	var front := unit._visual.global_basis.z
	assert_float(front.x).is_greater(0.9)
