extends GdUnitTestSuite
## GDD: AI opponent, alone.


func test_the_ai_builds_an_economy_and_an_army() -> void:
	var fixture := MatchFixture.create(self, [1])
	var world := fixture.world
	fixture.run(300)
	assert_bool(world.has_completed(1, &"war_forge")).is_true()
	assert_bool(world.has_completed(1, &"warehouse")).is_true()
	assert_int(fixture.workers(1).size()).is_equal(AiLevel.new().worker_target)
	assert_int(world.units.filter(func(u: GameUnit) -> bool: return u.team == 1 and not u.data.is_worker()).size()).is_greater(1)


func test_both_sides_build_the_same_base() -> void:
	var fixture := MatchFixture.create(self, [0, 1])
	var world := fixture.world
	fixture.run(60)
	var base_of := func(team: int) -> Array:
		return world.buildings.filter(func(b: GameBuilding) -> bool: return b.team == team).map(func(b: GameBuilding) -> Vector2:
			return b.ground() if team == 0 else Vector2(world.map.size.x - b.ground().x, b.ground().y))
	var west: Array = base_of.call(0)
	assert_int(west.size()).is_equal(3)
	assert_array(base_of.call(1)).is_equal(west)


func test_it_scouts_and_remembers_what_it_saw() -> void:
	var fixture := MatchFixture.create(self, [1])
	var world := fixture.world
	fixture.unit(&"marksman", 0, Vector2(50, 96))
	for i in 3:
		fixture.unit(&"warrior", 1, Vector2(150, 90 + 3 * i))
	fixture.run(2.0)
	var scouts := world.units.filter(func(u: GameUnit) -> bool: return u.team == 1 and not u.data.is_worker() and u.brain.order != null)
	assert_int(scouts.size()).is_equal(1)
	var scout: GameUnit = scouts[0]
	var is_near := func(at: Vector2) -> bool: return not is_instance_valid(scout) or scout.ground().distance_to(at) < 12.0
	assert_float(fixture.run_until(is_near.bind(Vector2(96, 36)), 60.0)).is_greater(0.0)
	assert_float(fixture.run_until(is_near.bind(Vector2(51, 96)), 60.0)).is_greater(0.0)


func test_a_scout_stays_away_from_where_others_died() -> void:
	var fixture := MatchFixture.create(self, [1])
	var world := fixture.world
	for i in 3:
		fixture.unit(&"warrior", 1, Vector2(96, 36)).health.apply_damage(100000)
	for i in 3:
		fixture.unit(&"warrior", 1, Vector2(150, 90 + 3 * i))
	fixture.run(2.0)
	var scout: GameUnit = world.units.filter(func(u: GameUnit) -> bool: return u.team == 1 and not u.data.is_worker() and u.brain.order != null)[0]
	var closest := INF
	for i in 60:
		fixture.run(1.0)
		closest = minf(closest, scout.ground().distance_to(Vector2(96, 36)))
	assert_float(closest).is_greater(20.0)


func test_it_moves_to_an_outer_deposit_when_its_own_runs_out() -> void:
	var fixture := MatchFixture.create(self, [1])
	var world := fixture.world
	world.ledger.deposit(1, GameIds.MATERIALS, 400)
	for node in world.resource_nodes:
		if node.type == GameIds.MATERIALS and node.ground().x > 150:
			world.ledger.economy.extract(node.entity_id, GameIds.MATERIALS, 2800, 0)
			assert_int(world.ledger.economy.remaining(node.entity_id)).is_equal(200)
	var has_outpost := func() -> bool:
		return world.buildings.any(func(b: GameBuilding) -> bool: return b.team == 1 and b.is_completed and b.data.is_drop_off and b.ground().x < 130)
	assert_float(fixture.run_until(has_outpost, 240.0)).is_greater(0.0)
	# The workers follow, and the army is still built at home.
	fixture.run(90.0)
	assert_int(fixture.workers(1).filter(func(w: GameUnit) -> bool: return w.ground().x < 130).size()).is_greater(3)
	assert_bool(world.buildings.any(func(b: GameBuilding) -> bool: return b.team == 1 and b.data.id == &"war_forge" and b.ground().x > 130)).is_true()


func test_defenders_are_not_interrupted_while_they_fight() -> void:
	var fixture := MatchFixture.create(self, [1])
	var intruder := fixture.unit(&"heavy_tank", 0, Vector2(150, 96))
	intruder.weapon.projectile.damage = 0
	intruder.brain.give(UnitOrder.hold())
	var defender := fixture.unit(&"warrior", 1, Vector2(160, 96))
	fixture.run(1.5)
	var order := defender.brain.order
	assert_int(order.type).is_equal(UnitOrder.Type.ATTACK_MOVE)
	fixture.run(3.0)
	assert_bool(defender.is_alive()).is_true()
	assert_object(defender.brain.order).is_same(order)


func test_no_worker_goes_to_a_deposit_of_the_enemy() -> void:
	var fixture := MatchFixture.create(self, [1])
	var world := fixture.world
	for node in world.resource_nodes:
		if node.type == GameIds.AETHER and node.ground().x > 150:
			world.ledger.economy.extract(node.entity_id, GameIds.AETHER, 390, 0)
	var strays := func() -> bool: return fixture.workers(1).any(func(w: GameUnit) -> bool: return w.ground().x < 130)
	assert_float(fixture.run_until(strays, 200.0)).is_equal(-1.0)
	assert_int(world.resource_nodes.filter(func(n: ResourceNode) -> bool: return n.type == GameIds.AETHER).size()).is_equal(1)


func test_an_easy_opponent_has_fewer_workers_than_a_hard_one() -> void:
	var counts := {}
	for level in [AiLevel.EASY, AiLevel.HARD]:
		var fixture := MatchFixture.create(self)
		fixture.world.commanders.append(AiCommander.new(fixture.world, 1, AiLevel.of(level)))
		fixture.run(150.0)
		counts[level] = fixture.workers(1).size()
		fixture.world.free()
	assert_int(counts[AiLevel.EASY]).is_less_equal(AiLevel.of(AiLevel.EASY).worker_target)
	assert_int(counts[AiLevel.HARD]).is_greater(counts[AiLevel.EASY])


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
