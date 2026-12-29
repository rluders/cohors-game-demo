extends GdUnitTestSuite
## GDD: Groups. Shapes, rows by role, and one speed for the group.

const POINT := Vector2(96, 119)

var _match: Node
var _world: MatchWorld


func before_test() -> void:
	GameSession.ai_enabled = false
	_match = auto_free(load(GameSession.MATCH_SCENE).instantiate())
	add_child(_match)
	_world = _match.world
	_world.set_physics_process(false)


func after_test() -> void:
	GameSession.ai_enabled = true


func _group(ids: Array[StringName], at := POINT) -> Array[GameUnit]:
	var units: Array[GameUnit] = []
	for i in ids.size():
		units.append(_world.spawn_unit(_world.catalog.unit(ids[i]), GameIds.PLAYER, at + Vector2(i % 4, i / 4) * 1.2))
	return units


func _order(units: Array[GameUnit], point: Vector2, type := Command.MOVE) -> Array[Command]:
	var ids: Array[int] = []
	ids.assign(units.map(func(unit: GameUnit) -> int: return unit.entity_id))
	var built: Array[Command] = _match.commands.build_formation_commands(ids, _match.commands.formation, Vector3(point.x, 0, point.y), null, type)
	for command in built:
		_world.registry.resolve(command.recipients[0])._on_command_issued(String(type), command.target_position, {"payload": command.payload})
	return built


func test_every_shape_has_a_place_for_everybody() -> void:
	var units := _group([&"infantry", &"infantry", &"infantry", &"marksman", &"heavy_tank", &"field_medic", &"engineer", &"infantry", &"infantry"])
	for shape in GroupFormation.Shape.size():
		assert_int(_match.commands.shape).is_equal(shape)
		var built := _order(units, POINT + Vector2(0, -20))
		assert_int(built.size()).is_equal(units.size())
		for a in built:
			for b in built:
				assert_bool(a == b or a.target_position.distance_to(b.target_position) > 0.9).override_failure_message("two in one place, shape %d" % shape).is_true()
		_match.commands.next_shape()
	assert_int(_match.commands.shape).is_equal(GroupFormation.Shape.LINE)


func test_roles_have_their_rows() -> void:
	var units := _group([&"field_medic", &"marksman", &"infantry", &"infantry"])
	for shape: GroupFormation.Shape in [GroupFormation.Shape.LINE, GroupFormation.Shape.COLUMN, GroupFormation.Shape.WEDGE]:
		var places := GroupFormation.places(units, shape, POINT + Vector2(0, -30), EntityRegistryView.new(_world.registry, null), Vector2(0, -1))
		assert_float(places[units[0].entity_id].y).is_greater(places[units[1].entity_id].y)
		assert_float(places[units[1].entity_id].y).is_greater(places[units[2].entity_id].y)


func test_a_group_walks_at_the_speed_of_the_slowest_until_it_is_hit() -> void:
	var units := _group([&"infantry", &"annihilator"])
	units.append(_world.spawn_unit(_world.catalog.unit(&"infantry"), GameIds.PLAYER, POINT + Vector2(4, 0)))
	_order(units, POINT + Vector2(0, 24))
	for i in 45:
		_world.step()
	assert_float(units[0].mover.velocity.length()).is_between(2.0, 2.7)
	units[0].health.apply_damage(1)
	for i in 30:
		_world.step()
	assert_float(units[0].mover.velocity.length()).is_greater(3.5)
	assert_float(units[2].mover.velocity.length()).is_less(2.8)


func test_an_order_to_a_low_wall_puts_soldiers_behind_it() -> void:
	var wall: Rect2i = _world.map.low_walls[0]
	var units := _group([&"infantry", &"infantry", &"marksman", &"field_medic"], Vector2(wall.position) + Vector2(-8, 0))
	_order(units, Vector2(wall.position) + Vector2(0.5, 2))
	for i in 180:
		_world.step()
	for unit: GameUnit in units.slice(0, 3):
		assert_float(unit.ground().distance_to(Vector2(wall.position.x - 0.5, unit.ground().y))).is_less(0.5)
		assert_float(NavigationService.distance_to(wall, unit.ground())).is_less(1.0)
	assert_float(units[3].ground().x).is_less(wall.position.x - 2.0)
	assert_float(units[0].ground().distance_to(units[1].ground())).is_greater(0.7)


func test_a_squad_is_selected_together_and_ends_with_its_last_but_one() -> void:
	var units := _group([&"infantry", &"infantry", &"marksman", &"engineer"])
	assert_str(_world.squads.form([units[0], units[3]] as Array[GameUnit])).is_not_empty()
	assert_str(_world.squads.form(units)).is_empty()
	assert_int(_world.squads.of(units[3])).is_equal(SquadService.NONE)
	_match.selection.select_ids([units[1].entity_id] as Array[int])
	assert_array(_match.selection.get_selected_ids()).contains_exactly_in_any_order([units[0].entity_id, units[1].entity_id, units[2].entity_id])
	MatchFixture.kill(units[0])
	assert_int(_world.squads.members(_world.squads.of(units[1])).size()).is_equal(2)
	MatchFixture.kill(units[1])
	assert_int(_world.squads.of(units[2])).is_equal(SquadService.NONE)
	assert_array(_world.squads.squads_of(GameIds.PLAYER)).is_empty()


func test_who_is_helped_up_goes_back_to_the_squad() -> void:
	var units := _group([&"infantry", &"infantry", &"infantry"])
	var medic := _world.spawn_unit(_world.catalog.unit(&"field_medic"), GameIds.PLAYER, POINT + Vector2(1, 2))
	_world.squads.form(units)
	units[0].health.apply_damage(100000)
	for unit: GameUnit in units.slice(1):
		unit.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, POINT + Vector2(0, 14)))
	assert_int(_world.squads.members(_world.squads.of(units[0])).size()).is_equal(3)
	for i in 450:
		_world.step()
	assert_bool(units[0].is_alive() and medic.is_alive()).is_true()
	assert_float(units[0].ground().distance_to(units[1].ground())).is_less(SquadService.APART + 0.5)


func test_a_key_forms_and_dissolves_a_squad() -> void:
	var units := _group([&"infantry", &"infantry"])
	_match.selection.select_ids([units[0].entity_id, units[1].entity_id] as Array[int])
	_match._on_order_pressed(Hud.SQUAD)
	assert_int(_world.squads.squads_of(GameIds.PLAYER).size()).is_equal(1)
	_match.hud._groups.refresh()
	assert_bool(_match.hud._groups._squad_slots[0].visible).is_true()
	_match._on_order_pressed(Hud.SQUAD)
	assert_array(_world.squads.squads_of(GameIds.PLAYER)).is_empty()
