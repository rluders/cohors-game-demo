extends GdUnitTestSuite
## GDD: Construction and Technology tree.

const SPOT := Vector2(35, 96)

var _fixture: MatchFixture
var _world: MatchWorld


func before_test() -> void:
	_fixture = MatchFixture.create(self)
	_world = _fixture.world
	_fixture.run(0.2)


func _place(id: StringName, at := SPOT) -> GameBuilding:
	var data := _world.catalog.building(id)
	return _world.construction.place(0, data, _world.construction.snap(data, at))


func test_building_takes_the_designed_time_and_unlocks_the_next_tier() -> void:
	var barracks := _world.catalog.building(&"barracks")
	var hangar := _world.catalog.building(&"armored_hangar")
	_world.ledger.deposit(0, GameIds.AETHER, 100)
	var site := _place(&"barracks")
	assert_object(site).is_not_null()
	assert_int(_world.ledger.amount(0, GameIds.MATERIALS)).is_equal(500 - barracks.cost_materials)
	assert_str(_world.construction.problem(0, hangar, Vector2(35.5, 80.5))).is_equal("Requires Barracks")
	var builder := _fixture.workers(0)[0]
	builder.brain.give(UnitOrder.on_target(UnitOrder.Type.BUILD, site))
	assert_float(_fixture.run_until(func() -> bool: return site.progress > 0.0, 20)).is_greater_equal(0.0)
	var seconds := _fixture.run_until(func() -> bool: return site.is_completed, 60)
	assert_float(seconds).is_equal_approx(barracks.work / 5.0, 0.3)
	assert_int(site.health.current_health).is_equal(barracks.max_health)
	assert_str(_world.construction.problem(0, hangar, Vector2(35.5, 80.5))).is_not_equal("Requires Barracks")


func test_a_preview_and_a_commit_agree() -> void:
	var farm := _world.catalog.building(&"farm")
	for x in range(6, 60, 6):
		for y in range(70, 124, 9):
			var at := _world.construction.snap(farm, Vector2(x, y))
			_world.ledger.deposit(0, GameIds.MATERIALS, 1000)
			var allowed := _world.construction.problem(0, farm, at).is_empty()
			var site := _world.construction.place(0, farm, at)
			assert_bool(site != null).is_equal(allowed)


func test_sites_never_overlap() -> void:
	assert_object(_place(&"farm")).is_not_null()
	assert_object(_place(&"farm")).is_null()
	assert_object(_place(&"farm", SPOT + Vector2(3, 0))).is_null()


func test_cancelling_refunds_and_frees_the_ground() -> void:
	var site := _place(&"farm")
	_fixture.run(1)
	assert_bool(_world.navigation.is_free(GameIds.GROUND, SPOT)).is_false()
	var before := _world.ledger.amount(0, GameIds.MATERIALS)
	_world.construction.cancel(site)
	assert_int(_world.ledger.amount(0, GameIds.MATERIALS) - before).is_equal(90)
	assert_bool(_world.navigation.is_free(GameIds.GROUND, SPOT)).is_true()
	assert_object(_place(&"farm")).is_not_null()


func test_destroying_a_building_frees_the_ground() -> void:
	var farm := _fixture.building(&"farm", 0, Vector2(35.5, 96.5))
	assert_int(_world.ledger.supply_capacity(0)).is_equal(20)
	farm.health.apply_damage(100000)
	assert_int(_world.ledger.supply_capacity(0)).is_equal(10)
	assert_bool(_world.navigation.is_free(GameIds.GROUND, SPOT)).is_true()
	assert_object(_place(&"farm")).is_not_null()


func test_units_walk_out_of_a_new_footprint() -> void:
	var worker := _fixture.workers(0)[0]
	worker.brain.stop()
	var guard := _fixture.unit(&"infantry", 0, SPOT)
	var site := _place(&"farm")
	assert_object(site).is_not_null()
	_fixture.run(5)
	assert_bool(site.footprint().has_point(guard.ground())).is_false()
	assert_bool(_world.navigation.is_free(GameIds.GROUND, SPOT)).is_false()


func test_a_shipyard_only_fits_a_coastal_site() -> void:
	_fixture.building(&"barracks", 0, Vector2(40, 90))
	_world.ledger.deposit(0, GameIds.AETHER, 100)
	var data := _world.catalog.building(&"coastal_shipyard")
	assert_str(_world.construction.problem(0, data, Vector2(35.5, 105))).is_equal("Needs a coastal build site")
	_fixture.unit(&"infantry", 0, Vector2(23.5, 34))
	_fixture.run(0.3)
	assert_str(_world.construction.problem(0, data, _world.construction.snap(data, Vector2(23, 40)))).is_empty()


func test_repair_costs_materials_and_stops_at_full_health() -> void:
	var farm := _fixture.building(&"farm", 0, Vector2(35.5, 96.5))
	farm.health.apply_damage(80)
	var worker := _fixture.workers(0)[0]
	for other in _fixture.workers(0):
		other.brain.stop()
	var before := _world.ledger.amount(0, GameIds.MATERIALS)
	worker.brain.give(UnitOrder.on_target(UnitOrder.Type.REPAIR, farm))
	_fixture.run(25)
	assert_int(farm.health.current_health).is_equal(farm.data.max_health)
	assert_int(before - _world.ledger.amount(0, GameIds.MATERIALS)).is_equal(10)
	assert_bool(worker.brain.is_idle()).is_true()


func test_idle_workers_repair_vehicles_by_themselves_one_worker_each() -> void:
	_fixture.clear_units()
	var tank := _fixture.unit(&"heavy_tank", 0, Vector2(35.5, 96.5))
	var farm := _fixture.building(&"farm", 0, Vector2(41, 101))
	var workers: Array[GameUnit] = [_fixture.unit(&"engineer", 0, Vector2(31, 97)), _fixture.unit(&"engineer", 0, Vector2(31, 99))]
	tank.health.apply_damage(60)
	farm.health.apply_damage(60)
	_fixture.run(1)
	assert_int(workers.filter(func(w: GameUnit) -> bool: return w.brain.is_repairing(tank)).size()).is_equal(1)
	assert_bool(workers.any(func(w: GameUnit) -> bool: return w.brain.is_repairing(farm))).is_true()
	_fixture.run(14)
	assert_int(tank.health.current_health).is_equal(tank.data.max_health)
	assert_bool(workers.all(func(w: GameUnit) -> bool: return w.brain.is_idle())).is_true()
