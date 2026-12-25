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


func test_a_match_repeats_exactly_at_any_frame_rate() -> void:
	var first := await _play(0)
	assert_str(await _play(1)).is_equal(first)
	assert_str(await _play(7)).is_equal(first)


# The state after ninety seconds between two computer players, with an engine frame after every `ticks_per_frame` ticks.
func _play(ticks_per_frame: int) -> String:
	var fixture := MatchFixture.create(self, [0, 1])
	for tick in 90 * GameIds.TICKS_PER_SECOND:
		fixture.world.step()
		if ticks_per_frame > 0 and tick % ticks_per_frame == 0:
			await get_tree().process_frame
	var state := PackedStringArray()
	for unit in fixture.world.units:
		state.append("%s %s %d" % [unit.data.id, unit.position, unit.health.current_health])
	for team in GameIds.TEAMS:
		state.append("%d" % fixture.world.ledger.amount(team, GameIds.MATERIALS))
	# Two worlds at once would share a registry.
	fixture.world.free()
	return "\n".join(state)
