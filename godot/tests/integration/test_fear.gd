extends GdUnitTestSuite
## GDD: Fear.

const FIELD := Vector2(96, 119)

var _fixture: MatchFixture
var _world: MatchWorld


func before_test() -> void:
	_fixture = MatchFixture.create(self)
	_world = _fixture.world
	_fixture.clear_units()


func _wound(unit: GameUnit, share: float) -> void:
	var amount := roundi(unit.health.max_health * share)
	unit.health.apply_damage(amount)
	_world.fear.report_wound(unit, amount, EntityId.INVALID)


func test_wounds_and_losses_frighten_people_but_no_machines() -> void:
	var soldier := _fixture.unit(&"infantry", 0, FIELD)
	var tank := _fixture.unit(&"heavy_tank", 0, FIELD + Vector2(3, 3))
	var comrade := _fixture.unit(&"infantry", 0, FIELD + Vector2(2, 0))
	_fixture.run(0.2)
	_wound(soldier, 0.3)
	_wound(tank, 0.9)
	_fixture.run(0.1)
	var before := _world.fear.of(soldier)
	assert_float(before).is_greater(0.1)
	assert_float(_world.fear.of(tank)).is_equal(0.0)
	comrade.health.apply_damage(100000)
	_fixture.run(0.1)
	assert_float(_world.fear.of(soldier)).is_greater(before + 0.1)


func test_comrades_and_a_strong_heart_help() -> void:
	var alone := _fixture.unit(&"infantry", 0, FIELD)
	var warrior := _fixture.unit(&"warrior", 0, FIELD + Vector2(0, 30))
	var group: Array[GameUnit] = []
	for i in 5:
		group.append(_fixture.unit(&"infantry", 0, FIELD + Vector2(i, -30)))
	_fixture.run(1)
	for unit: GameUnit in [alone, warrior, group[0]]:
		_wound(unit, 0.6)
	_fixture.run(0.1)
	assert_float(_world.fear.of(group[0])).is_less(_world.fear.of(alone))
	assert_float(_world.fear.of(warrior)).is_less(_world.fear.of(alone))


func test_panic_makes_a_soldier_run_and_then_do_as_told() -> void:
	var soldier := _fixture.unit(&"infantry", 0, FIELD)
	var enemy := _fixture.unit(&"infantry", 1, FIELD + Vector2(5, 0))
	enemy.brain.give(UnitOrder.hold())
	enemy.weapon.damage = 0
	soldier.health.set_max_health(5000)
	_fixture.give(soldier, UnitOrder.Type.ATTACK_MOVE, FIELD + Vector2(20, 0))
	_fixture.run(0.5)
	soldier.health.set_max_health(1000)
	_world.fear.report_wound(soldier, 1000, enemy.entity_id)
	_fixture.run(0.2)
	assert_bool(_world.fear.is_panicking(soldier)).is_true()
	assert_object(soldier.brain.order).is_null()
	assert_bool(soldier.brain.is_idle()).is_false()
	var distance := soldier.ground().distance_to(enemy.ground())
	_fixture.give(soldier, UnitOrder.Type.MOVE, FIELD + Vector2(-20, 0))
	assert_object(soldier.brain.order).is_null()
	_fixture.run(2)
	assert_float(soldier.ground().distance_to(enemy.ground())).is_greater(distance + 2.0)
	assert_float(_fixture.run_until(func() -> bool: return soldier.brain.order != null, 15)).is_greater(0.0)
	assert_vector(soldier.brain.order.point).is_equal(FIELD + Vector2(-20, 0))


func test_a_shaken_soldier_leaves_the_open_unless_it_holds() -> void:
	var free := _fixture.unit(&"infantry", 0, FIELD)
	var holding := _fixture.unit(&"infantry", 0, FIELD + Vector2(0, 1.5))
	var enemy := _fixture.unit(&"infantry", 1, FIELD + Vector2(6, 0))
	enemy.brain.give(UnitOrder.hold())
	holding.brain.give(UnitOrder.hold())
	_fixture.run(0.3)
	for unit: GameUnit in [free, holding]:
		unit.health.set_max_health(1000)
		_world.fear.report_wound(unit, 650, enemy.entity_id)
	_fixture.run(2.5)
	assert_float(free.ground().distance_to(FIELD)).is_greater(1.0)
	assert_float(holding.ground().distance_to(FIELD + Vector2(0, 1.5))).is_less(0.5)


func test_a_frightened_worker_goes_back_to_work() -> void:
	var worker := _fixture.unit(&"engineer", 0, FIELD)
	var node: ResourceNode = _world.resource_nodes[0]
	worker.brain.give(UnitOrder.on_target(UnitOrder.Type.GATHER, node))
	_world.fear.report_wound(worker, worker.health.max_health, EntityId.INVALID)
	_fixture.run(0.2)
	assert_object(worker.brain.order).is_null()
	assert_float(_fixture.run_until(func() -> bool: return worker.brain.order != null, 15)).is_greater(0.0)
	assert_int(worker.brain.order.type).is_equal(UnitOrder.Type.GATHER)
