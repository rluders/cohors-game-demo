extends GdUnitTestSuite
## GDD: AI opponent, alone.


func test_the_ai_builds_an_economy_and_an_army() -> void:
	var fixture := MatchFixture.create(self, [1])
	var world := fixture.world
	fixture.run(300)
	assert_bool(world.has_completed(1, &"war_forge")).is_true()
	assert_bool(world.has_completed(1, &"warehouse")).is_true()
	assert_int(fixture.workers(1).size()).is_equal(AiCommander.WORKER_TARGET)
	assert_int(world.units.filter(func(u: GameUnit) -> bool: return u.team == 1 and not u.data.is_worker()).size()).is_greater(1)
