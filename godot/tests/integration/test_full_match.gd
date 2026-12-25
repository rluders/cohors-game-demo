extends GdUnitTestSuite
## The smoke test of every system together: two AIs play a whole match on Rift Basin.


func test_two_ais_finish_a_match() -> void:
	var fixture := MatchFixture.create(self, [0, 1])
	var world := fixture.world
	var produced := {}
	world.unit_spawned.connect(func(unit: GameUnit) -> void: produced[unit.data.id] = produced.get(unit.data.id, 0) + 1)
	while not world.is_over and world.elapsed_seconds() < 25 * 60:
		fixture.run(1)
		await get_tree().process_frame
	print("Match over after %d s, produced %s, upgrades %s" % [world.elapsed_seconds(), produced, GameIds.TEAMS.map(world.upgrades.count)])
	assert_bool(world.is_over).is_true()
	# The match length the design aims for is 12 to 20 minutes against a player; two AIs should be near it.
	assert_int(world.elapsed_seconds()).is_greater(6 * 60)
	assert_array(produced.keys()).contains([&"heavy_tank", &"colossus", &"infantry", &"warrior"])
	assert_int(world.units.size()).is_less(200)
