extends GdUnitTestSuite
## GDD: AI opponent, its ships and aircraft.

var _fixture: MatchFixture
var _world: MatchWorld


# The Clans are the computer; `soldiers` of theirs wait at home.
func _start(soldiers: int) -> void:
	_fixture = MatchFixture.create(self, [1])
	_world = _fixture.world
	for i in soldiers:
		_fixture.unit(&"warrior", 1, Vector2(152 + 2 * (i % 3), 92 + 3 * (i / 3)))


func test_raiders_fly_around_the_army_and_kill_workers() -> void:
	_start(0)
	var raiders: Array[GameUnit] = [_fixture.unit(&"storm_roc", 1, Vector2(160, 96)), _fixture.unit(&"storm_roc", 1, Vector2(164, 96))]
	var workers := _fixture.workers(0).size()
	var closest := INF
	for i in 60:
		_fixture.run(1.0)
		for raider in raiders:
			if raider.is_alive():
				closest = minf(closest, raider.ground().distance_to(_world.map.rift_site))
	assert_int(_fixture.workers(0).size()).is_less(workers)
	assert_float(closest).is_greater(40.0)


func test_a_raid_turns_back_from_strong_air_defence() -> void:
	_start(0)
	for i in 6:
		_fixture.unit(&"marksman", 0, Vector2(14 + 3 * i, 82))
	var raiders: Array[GameUnit] = [_fixture.unit(&"storm_roc", 1, Vector2(160, 96)), _fixture.unit(&"storm_roc", 1, Vector2(164, 96))]
	var is_near := func() -> bool: return raiders.any(func(u: Variant) -> bool: return is_instance_valid(u) and u.ground().x < 60.0)
	assert_float(_fixture.run_until(is_near, 40.0)).is_greater(0.0)
	var is_home := func() -> bool: return raiders.any(func(u: Variant) -> bool: return is_instance_valid(u) and u.is_alive() and u.ground().x > 150.0)
	assert_float(_fixture.run_until(is_home, 40.0)).is_greater(0.0)


func test_fighters_are_bought_only_against_known_aircraft() -> void:
	_start(8)
	var fleet := AiFleet.new(_world, 0, AiLevel.new())
	for i in 6:
		_fixture.unit(&"infantry", 0, Vector2(40 + 2 * i, 96))
	_fixture.unit(&"heavy_tank", 0, Vector2(36, 96))
	var interceptor := _world.catalog.unit(&"interceptor")
	_fixture.run(0.5)
	assert_bool(fleet.wants(interceptor)).is_false()
	var roc := _fixture.unit(&"storm_roc", 1, Vector2(48, 90))
	_fixture.run(0.5)
	assert_bool(fleet.wants(interceptor)).is_true()
	_fixture.unit(&"interceptor", 0, Vector2(20, 96))
	assert_bool(fleet.wants(interceptor)).is_false()
	assert_bool(roc != null).is_true()


func test_it_builds_a_shipyard_and_guards_its_outpost() -> void:
	_start(8)
	_fixture.unit(&"colossus", 1, Vector2(150, 84))
	_fixture.building(&"war_forge", 1, Vector2(172, 104))
	_fixture.building(&"war_engine_foundry", 1, Vector2(180, 90))
	_fixture.building(&"sky_roost", 1, Vector2(180, 104))
	_fixture.building(&"warehouse", 1, Vector2(106, 38))
	for i in 3:
		_fixture.building(&"warehouse", 1, Vector2(184, 112 + 6 * i))
	_world.ledger.deposit(1, GameIds.MATERIALS, 3000)
	_world.ledger.deposit(1, GameIds.AETHER, 600)
	var has_yard := func() -> bool: return _world.has_completed(1, &"tide_forge")
	assert_float(_fixture.run_until(has_yard, 180.0)).is_greater(0.0)
	var is_on_guard := func() -> bool: return _world.units.any(func(u: GameUnit) -> bool:
		return u.data.domain == GameIds.WATER and u.ground().distance_to(Vector2(106, 26)) < 10.0)
	assert_float(_fixture.run_until(is_on_guard, 180.0)).is_greater(0.0)


func test_an_easy_opponent_has_neither() -> void:
	_start(8)
	var fleet := AiFleet.new(_world, 1, AiLevel.of(AiLevel.EASY))
	_fixture.building(&"warehouse", 1, Vector2(106, 38))
	assert_bool(fleet.wants(_world.catalog.unit(&"storm_roc"))).is_false()
	assert_bool(fleet.wants(_world.catalog.unit(&"war_barge"))).is_false()
