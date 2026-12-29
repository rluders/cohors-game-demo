extends GdUnitTestSuite
## GDD: Healing (Unit Stat Baseline).

const FIELD := Vector2(96, 119)

var _fixture: MatchFixture
var _world: MatchWorld


func before_test() -> void:
	_fixture = MatchFixture.create(self)
	_fixture.clear_units()
	_world = _fixture.world


func _unit(id: StringName, at: Vector2, team := 0) -> GameUnit:
	return _world.spawn_unit(_world.catalog.unit(id), team, at)


func test_both_factions_have_a_healer_that_treats_the_wounded_by_itself() -> void:
	var row := 0
	for id: StringName in [&"field_medic", &"bonemender"]:
		var at := FIELD + Vector2(0, row * 12)
		row += 1
		var healer := _unit(id, at)
		var soldier := _unit(&"infantry", at + Vector2(6, 0))
		soldier.health.apply_damage(60)
		var seconds := _fixture.run_until(func() -> bool: return not soldier.is_wounded(), 30)
		assert_float(seconds).is_between(60.0 / healer.data.heal_per_second - 1.0, 60.0 / healer.data.heal_per_second + 4.0)
		assert_int(soldier.health.current_health).is_equal(soldier.health.max_health)


func test_the_worst_off_comes_first_and_machines_and_enemies_never() -> void:
	var healer := _unit(&"field_medic", FIELD)
	var scratched := _unit(&"infantry", FIELD + Vector2(2, 0))
	var bleeding := _unit(&"infantry", FIELD + Vector2(-2, 0))
	var tank := _unit(&"heavy_tank", FIELD + Vector2(0, 5))
	scratched.health.apply_damage(20)
	bleeding.health.apply_damage(100)
	tank.health.apply_damage(300)
	var tank_health := tank.health.current_health
	_fixture.run(3)
	assert_int(scratched.health.current_health).is_equal(scratched.health.max_health - 20)
	assert_int(bleeding.health.current_health).is_greater(bleeding.health.max_health - 100)
	_fixture.run(25)
	assert_bool(scratched.is_wounded() or bleeding.is_wounded()).is_false()
	assert_int(tank.health.current_health).is_equal(tank_health)
	assert_bool(healer.brain.is_idle()).is_true()


func test_on_hold_it_stays_where_it_is() -> void:
	var healer := _unit(&"field_medic", FIELD)
	healer.brain.give(UnitOrder.hold())
	var far := _unit(&"infantry", FIELD + Vector2(7, 0))
	var near := _unit(&"infantry", FIELD + Vector2(-2, 0))
	far.health.apply_damage(100)
	near.health.apply_damage(12)
	_fixture.run(5)
	assert_float(healer.ground().distance_to(FIELD)).is_less(0.5)
	assert_bool(near.is_wounded()).is_false()
	assert_bool(far.is_wounded()).is_true()


func test_a_right_click_sends_it_to_the_wounded_and_then_it_is_done() -> void:
	var healer := _unit(&"bonemender", FIELD)
	var soldier := _unit(&"warrior", FIELD + Vector2(20, 0))
	soldier.health.apply_damage(30)
	var order := healer.brain.order_for(soldier)
	assert_int(order.type).is_equal(UnitOrder.Type.HEAL)
	healer.brain.give(order)
	assert_float(_fixture.run_until(func() -> bool: return not soldier.is_wounded(), 20)).is_greater(0.0)
	_fixture.run(0.5)
	assert_bool(healer.brain.is_idle()).is_true()


func test_it_helps_the_fallen_under_fire() -> void:
	var healer := _unit(&"field_medic", FIELD)
	var soldier := _unit(&"infantry", FIELD + Vector2(3, 0))
	var enemy := _unit(&"builder", FIELD + Vector2(0, 4), 1)
	soldier.health.apply_damage(100000)
	_fixture.run(1)
	assert_bool(enemy.is_alive()).is_true()
	assert_int(healer.brain.order.type).is_equal(UnitOrder.Type.RESCUE)
	assert_float(_fixture.run_until(soldier.is_alive, 12)).is_greater(0.0)


func test_the_computer_trains_a_healer_once_it_has_soldiers_to_heal() -> void:
	var commander := AiCommander.new(_world, 1)
	var data := _world.catalog.unit(&"bonemender")
	for i in 4:
		_unit(&"warrior", FIELD + Vector2(i * 2, 0), 1)
	assert_bool(commander._needs_healer(data)).is_false()
	_unit(&"warrior", FIELD + Vector2(8, 0), 1)
	assert_bool(commander._needs_healer(data)).is_true()
	_unit(&"bonemender", FIELD + Vector2(10, 0), 1)
	assert_bool(commander._needs_healer(data)).is_false()


# The enemy stands far enough away for a refuge in reach, and is told to hold so that it does not follow.
func _fallen_under_fire() -> Array[GameUnit]:
	var healer := _unit(&"field_medic", FIELD + Vector2(-4, 0))
	var soldier := _unit(&"infantry", FIELD)
	var enemy := _unit(&"infantry", FIELD + Vector2(5, 0), 1)
	enemy.brain.give(UnitOrder.hold())
	healer.health.set_max_health(5000)
	soldier.health.apply_damage(100000)
	return [healer, soldier, enemy]


func test_it_drags_the_fallen_out_of_fire_and_then_gets_them_up() -> void:
	var all := _fallen_under_fire()
	var healer := all[0]
	var soldier := all[1]
	assert_float(_fixture.run_until(func() -> bool: return healer.drags == soldier, 6)).is_greater_equal(0.0)
	var from := soldier.ground()
	assert_float(_fixture.run_until(func() -> bool: return healer.drags == null, 12)).is_greater(0.0)
	assert_bool(soldier.is_down()).is_true()
	assert_float(soldier.ground().distance_to(from)).is_greater(0.5)
	assert_float(healer.ground().distance_to(soldier.ground())).is_less(1.5)
	assert_vector(_world.refuge.find(healer, healer.ground(), 14.0)).is_equal(healer.ground())
	assert_bool(_world.navigation.is_free(GameIds.GROUND, soldier.ground())).is_true()
	assert_float(_fixture.run_until(soldier.is_alive, 8)).is_greater(0.0)


func test_it_lets_go_when_it_is_ordered_away_and_is_fast_again() -> void:
	var all := _fallen_under_fire()
	var healer := all[0]
	_fixture.run_until(func() -> bool: return healer.drags != null, 6)
	_fixture.run(0.5)
	var at := all[1].ground()
	var from := healer.ground()
	_fixture.give(healer, UnitOrder.Type.MOVE, from + Vector2(-20, 0))
	_fixture.run(2)
	assert_object(healer.drags).is_null()
	assert_float(all[1].ground().distance_to(at)).is_less(0.5)
	assert_float(healer.ground().distance_to(from)).is_greater(6.5)


func test_it_treats_on_the_spot_where_nobody_shoots() -> void:
	var healer := _unit(&"bonemender", FIELD)
	var soldier := _unit(&"warrior", FIELD + Vector2(4, 0))
	soldier.health.apply_damage(100000)
	var at := soldier.ground()
	assert_float(_fixture.run_until(func() -> bool: assert(healer.drags == null); return soldier.is_alive(), 10)).is_greater(0.0)
	assert_float(soldier.ground().distance_to(at)).is_less(1.0)


func test_soldiers_shoot_first_at_the_enemy_who_aims_at_a_helper() -> void:
	var all := _fallen_under_fire()
	var healer := all[0]
	var guard := _unit(&"infantry", FIELD + Vector2(0, -3))
	guard.brain.give(UnitOrder.hold())
	# Nearer to the guard than the one who aims at the helper, and harmless.
	var near := _unit(&"builder", FIELD + Vector2(1, -5), 1)
	near.brain.give(UnitOrder.hold())
	near.health.set_max_health(5000)
	all[2].health.set_max_health(5000)
	assert_float(_fixture.run_until(func() -> bool: return healer.drags != null, 6)).is_greater_equal(0.0)
	_fixture.run(0.6)
	var before := all[2].health.current_health
	var near_before := near.health.current_health
	_fixture.run(0.8)
	assert_bool(healer.drags != null or all[1].is_down()).is_true()
	assert_int(all[2].health.current_health).is_less(before)
	assert_int(near.health.current_health).is_equal(near_before)


func test_an_idle_soldier_gets_out_of_the_fire_of_someone_it_cannot_reach() -> void:
	var soldier := _unit(&"infantry", FIELD)
	soldier.health.set_max_health(5000)
	var shooter := _unit(&"marksman", FIELD + Vector2(11.5, 0), 1)
	shooter.brain.give(UnitOrder.hold())
	_fixture.run(12)
	assert_float(soldier.ground().distance_to(FIELD)).is_greater(1.0)
	assert_int(soldier.health.current_health).is_less(5000)
	var health := soldier.health.current_health
	_fixture.run(6)
	assert_int(soldier.health.current_health).is_equal(health)
