extends GdUnitTestSuite
## GDD: Downed soldiers.

const FIELD := Vector2(96, 119)

var _fixture: MatchFixture
var _world: MatchWorld


func before_test() -> void:
	_fixture = MatchFixture.create(self)
	_fixture.clear_units()
	_world = _fixture.world


func test_a_soldier_without_help_dies_when_the_time_is_up() -> void:
	var soldier := _soldier(&"infantry", 0, FIELD)
	var supply := _world.ledger.supply_used(0)
	_fixture.give(soldier, UnitOrder.Type.MOVE, FIELD + Vector2(20, 0))
	_fixture.run(1)
	soldier.health.apply_damage(100000)
	var at := soldier.ground()
	assert_bool(soldier.is_down()).is_true()
	assert_bool(soldier.is_alive()).is_false()
	assert_bool(_world.units.has(soldier)).is_false()
	_fixture.run(19)
	assert_float(soldier.ground().distance_to(at)).is_less(0.01)
	assert_int(_world.ledger.supply_used(0)).is_equal(supply)
	_fixture.run(1.5)
	assert_array(_world.fallen).is_empty()
	assert_int(_world.ledger.supply_used(0)).is_less(supply)


func test_a_right_click_gets_a_comrade_up_again() -> void:
	var soldier := _soldier(&"infantry", 0, FIELD)
	var worker := _soldier(&"engineer", 0, FIELD + Vector2(6, 0))
	soldier.health.apply_damage(100000)
	worker.brain.give(worker.brain.order_for(soldier))
	var seconds := _fixture.run_until(soldier.is_alive, 15)
	assert_float(seconds).is_between(4.0, 8.0)
	assert_int(soldier.health.current_health).is_equal(roundi(soldier.health.max_health * 0.3))
	assert_bool(_world.units.has(soldier)).is_true()
	_fixture.run(0.2)
	assert_bool(worker.brain.is_idle()).is_true()
	_fixture.give(soldier, UnitOrder.Type.MOVE, FIELD + Vector2(0, 5))
	_fixture.run(1)
	assert_bool(soldier.is_moving()).is_true()


func test_soldiers_on_an_attack_move_help_and_then_go_on() -> void:
	var goal := FIELD + Vector2(20, 0)
	var soldier := _soldier(&"infantry", 0, FIELD + Vector2(6, 2))
	var squad: Array[GameUnit] = [_soldier(&"infantry", 0, FIELD), _soldier(&"infantry", 0, FIELD + Vector2(0, 3))]
	soldier.health.apply_damage(100000)
	for helper in squad:
		_fixture.give(helper, UnitOrder.Type.ATTACK_MOVE, goal)
	_fixture.run(2)
	var helping := squad.filter(func(u: GameUnit) -> bool: return u.brain.order.type == UnitOrder.Type.RESCUE)
	assert_int(helping.size()).is_equal(1)
	assert_float(_fixture.run_until(soldier.is_alive, 15)).is_greater_equal(0.0)
	_fixture.run(12)
	for helper in squad:
		assert_float(helper.ground().distance_to(goal)).is_less(3.0)


func test_the_enemy_leaves_the_fallen_alone() -> void:
	var soldier := _soldier(&"warrior", 1, FIELD)
	var shooter := _soldier(&"infantry", 0, FIELD + Vector2(6, 0))
	shooter.brain.give(UnitOrder.on_target(UnitOrder.Type.ATTACK, soldier))
	_fixture.run(0.5)
	soldier.health.apply_damage(100000)
	_fixture.run(2)
	assert_object(shooter.weapon.get_acquired_target()).is_null()
	assert_bool(shooter.brain.is_idle()).is_true()
	assert_bool(soldier.is_down()).is_true()


func test_an_upgrade_finished_meanwhile_counts_after_the_rescue() -> void:
	var soldier := _soldier(&"warrior", 1, FIELD)
	var helper := _soldier(&"warrior", 1, FIELD + Vector2(2, 0))
	soldier.health.apply_damage(100000)
	for building in _world.catalog.buildings_of(GameIds.CLANS):
		for upgrade in _world.catalog.upgrades_at(building.id):
			_world.upgrades.complete(1, upgrade)
	assert_float(_fixture.run_until(soldier.is_alive, 15)).is_greater_equal(0.0)
	assert_int(soldier.health.max_health).is_equal(helper.health.max_health)
	assert_float(soldier.weapon.attack_range).is_equal(helper.weapon.attack_range)
	assert_int(soldier.weapon.damage).is_equal(helper.weapon.damage)
	# The upgrade sets the health up again; the soldier can still go down.
	soldier.health.apply_damage(100000)
	assert_bool(soldier.is_down()).is_true()


func test_workers_and_vehicles_are_destroyed_at_once() -> void:
	for id: StringName in [&"engineer", &"heavy_tank"]:
		var unit := _soldier(id, 0, FIELD)
		unit.health.apply_damage(100000)
		assert_array(_world.fallen).is_empty()
		assert_array(_world.units).is_empty()


func _soldier(id: StringName, team: int, at: Vector2) -> GameUnit:
	return _fixture.unit(id, team, at)
