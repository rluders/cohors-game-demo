extends GdUnitTestSuite
## GDD: Rift Site, match flow, commands and the AI opponent.


func _presence(fixture: MatchFixture, id: StringName, team: int, count: int) -> void:
	for i in count:
		fixture.unit(id, team, fixture.world.map.rift_site + Vector2(4, 0).rotated(TAU * i / count))


func test_capture_times(count: int, seconds: float, _test_parameters := [[2, 20.0], [5, 8.0]]) -> void:
	var fixture := MatchFixture.create(self)
	_presence(fixture, &"infantry", 0, count)
	var site := fixture.world.rift_site
	var taken := fixture.run_until(func() -> bool: return site.holder() == 0, 30)
	assert_float(taken).is_equal_approx(seconds, 1.0 / GameIds.TICKS_PER_SECOND + 0.001)


func test_one_unit_or_workers_never_capture() -> void:
	var fixture := MatchFixture.create(self)
	_presence(fixture, &"infantry", 0, 1)
	_presence(fixture, &"engineer", 0, 4)
	fixture.run(30)
	assert_int(fixture.world.rift_site.holder()).is_equal(GameIds.NEUTRAL)


func test_the_owner_is_granted_aether() -> void:
	var fixture := MatchFixture.create(self)
	_presence(fixture, &"infantry", 0, 5)
	fixture.run(41)
	assert_int(fixture.world.ledger.amount(0, GameIds.AETHER)).is_equal(40)
	assert_int(fixture.world.ledger.amount(1, GameIds.AETHER)).is_equal(0)


func test_losing_the_headquarters_loses_the_match() -> void:
	var fixture := MatchFixture.create(self)
	var winners := []
	fixture.world.match_ended.connect(func(team: int) -> void: winners.append(team))
	fixture.world.headquarters_of(1).health.apply_damage(100000)
	fixture.run(0.1)
	assert_array(winners).is_equal([0])
	assert_bool(fixture.world.is_over).is_true()


func test_surrender_gives_the_match_away() -> void:
	var fixture := MatchFixture.create(self)
	var winners := []
	fixture.world.match_ended.connect(func(team: int) -> void: winners.append(team))
	fixture.world.surrender(0)
	assert_array(winners).is_equal([1])


func test_orders_queue_and_attack_move_engages() -> void:
	var fixture := MatchFixture.create(self)
	fixture.clear_units()
	var unit := fixture.unit(&"infantry", 0, Vector2(60, 90))
	unit.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, Vector2(64, 90)))
	unit.brain.give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, Vector2(76, 90)), true)
	var enemy := fixture.unit(&"builder", 1, Vector2(76, 94))
	enemy.weapon.damage = 0
	fixture.run(20)
	# Hurt badly, a worker runs for its life, so it does not have to be dead.
	assert_int(enemy.health.current_health).is_less(enemy.health.max_health / 2)
	assert_float(unit.ground().distance_to(Vector2(76, 90))).is_less(2.0)


func test_ground_units_attack_structures_from_the_edge() -> void:
	var fixture := MatchFixture.create(self)
	fixture.clear_units()
	var farm := fixture.building(&"farm", 0, Vector2(70.5, 96.5))
	var warrior := fixture.unit(&"warrior", 1, Vector2(80, 96))
	warrior.brain.give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, Vector2(60, 96)))
	fixture.run(8)
	assert_int(farm.health.current_health).is_less(farm.data.max_health)
