extends GdUnitTestSuite
## GDD: Economy and Production.

const M := GameIds.MATERIALS


func _node(world: MatchWorld, type: StringName) -> ResourceNode:
	for node in world.resource_nodes:
		if node.type == type and node.ground().x < 40:
			return node
	return null


func test_gathering_conserves_resources() -> void:
	var fixture := MatchFixture.create(self)
	var world := fixture.world
	fixture.run(60)
	var extracted := 0
	for node in world.resource_nodes:
		if node.type == M:
			extracted += world.catalog.rules.materials_node_amount - world.ledger.economy.remaining(node.entity_id)
	var held := 0
	for worker in world.units:
		held += world.harvest.carried(worker)
	var delivered: int = world.ledger.amount(0, M) + world.ledger.amount(1, M) - 2 * world.catalog.rules.start_materials
	assert_int(delivered).is_greater(0)
	assert_int(extracted).is_equal(delivered + held)


func test_worker_income_is_in_the_designed_range() -> void:
	var fixture := MatchFixture.create(self)
	fixture.run(120)
	var trips: float = (fixture.world.ledger.amount(0, M) - 500) / 10.0 / 4
	assert_float(120.0 / trips).is_between(8.0, 12.0)


func test_an_exhausted_node_sends_workers_to_the_next() -> void:
	var fixture := MatchFixture.create(self)
	var world := fixture.world
	var first := fixture.workers(0)[0].brain.order.target as ResourceNode
	world.ledger.economy.extract(first.entity_id, M, world.ledger.economy.remaining(first.entity_id) - 20, first.entity_id)
	fixture.run(20)
	# Nodes are removed at the end of the frame.
	await get_tree().process_frame
	fixture.run(20)
	assert_bool(is_instance_valid(first)).is_false()
	for worker in fixture.workers(0):
		assert_bool(world.harvest.is_working(worker)).is_true()
		assert_object(world.harvest.last_node_of(worker)).is_not_null()


func test_workers_deliver_to_the_nearest_drop_off() -> void:
	var fixture := MatchFixture.create(self)
	var world := fixture.world
	# Everyone delivers at home first.
	fixture.run(40)
	var node := world.resource_nodes.filter(func(n: ResourceNode) -> bool: return n.type == GameIds.MATERIALS and n.ground().distance_to(Vector2(92, 36)) < 12.0)[0] as ResourceNode
	fixture.building(&"depot", 0, node.ground() + Vector2(-8, 0))
	var workers := fixture.workers(0)
	for worker in workers:
		worker.brain.give(UnitOrder.on_target(UnitOrder.Type.GATHER, node))
	fixture.run(40)
	var is_away := func() -> bool: return workers.any(func(w: GameUnit) -> bool: return w.ground().distance_to(node.ground()) > 20.0)
	assert_float(fixture.run_until(is_away, 60.0)).is_equal(-1.0)


func test_full_storage_makes_workers_wait_and_then_resume() -> void:
	var fixture := MatchFixture.create(self)
	var world := fixture.world
	world.ledger.deposit(0, M, 10000)
	assert_int(world.ledger.amount(0, M)).is_equal(1000)
	fixture.run(25)
	assert_int(world.ledger.amount(0, M)).is_equal(1000)
	assert_bool(world.harvest.is_waiting_for_storage(fixture.workers(0)[0])).is_true()
	world.ledger.spend(0, {M: 500})
	fixture.run(25)
	assert_int(world.ledger.amount(0, M)).is_greater(500)


func test_production_pays_reserves_and_refunds() -> void:
	var fixture := MatchFixture.create(self)
	var world := fixture.world
	var center := world.headquarters_of(0)
	var engineer := world.catalog.unit(&"engineer")
	fixture.clear_units()
	assert_str(world.production.enqueue(center, engineer)).is_empty()
	assert_str(world.production.enqueue(center, engineer)).is_empty()
	assert_int(world.ledger.amount(0, M)).is_equal(300)
	world.production.cancel(center, 1)
	assert_int(world.ledger.amount(0, M)).is_equal(400)
	fixture.run(engineer.production_seconds + 1.0)
	assert_int(fixture.workers(0).size()).is_equal(1)
	assert_int(world.ledger.supply_used(0)).is_equal(1)


func test_blocked_supply_resumes_by_itself() -> void:
	var fixture := MatchFixture.create(self)
	var world := fixture.world
	for i in 6:
		fixture.unit(&"engineer", 0, Vector2(40, 90 + i * 2))
	var engineer := world.catalog.unit(&"engineer")
	world.production.enqueue(world.headquarters_of(0), engineer)
	fixture.run(engineer.production_seconds + 3)
	assert_int(world.ledger.supply_used(0)).is_equal(10)
	assert_int(fixture.workers(0).size()).is_equal(10)
	fixture.building(&"farm", 0, Vector2(40.5, 110.5))
	fixture.run(engineer.production_seconds + 3)
	assert_int(fixture.workers(0).size()).is_equal(11)


func test_ships_leave_the_yard_on_water() -> void:
	var fixture := MatchFixture.create(self)
	var world := fixture.world
	var data := world.catalog.building(&"coastal_shipyard")
	var yard := fixture.building(&"coastal_shipyard", 0, world.construction.snap(data, Vector2(23, 30)))
	world.ledger.deposit(0, GameIds.AETHER, 100)
	yard.production.set_rally_point(Vector2(23, 96))
	var cutter := world.catalog.unit(&"patrol_cutter")
	assert_str(world.production.enqueue(yard, cutter)).is_empty()
	fixture.run(cutter.production_seconds + 10)
	var ships := world.units.filter(func(u: GameUnit) -> bool: return u.data == cutter)
	assert_int(ships.size()).is_equal(1)
	assert_bool(world.map.is_water(Vector2i(ships[0].ground()))).is_true()


func test_a_unit_without_a_free_exit_waits_for_one() -> void:
	var fixture := MatchFixture.create(self)
	var world := fixture.world
	fixture.clear_units()
	var center := world.headquarters_of(0)
	var ring := Rect2i(center.footprint()).grow(12)
	world.navigation.set_ground_blocked(ring, true)
	var engineer := world.catalog.unit(&"engineer")
	world.production.enqueue(center, engineer)
	fixture.run(engineer.production_seconds + 2)
	assert_int(fixture.workers(0).size()).is_equal(0)
	assert_bool(world.production.is_exit_blocked(center)).is_true()
	world.navigation.set_ground_blocked(ring, false)
	fixture.run(1)
	assert_int(fixture.workers(0).size()).is_equal(1)
	assert_bool(world.production.is_exit_blocked(center)).is_false()


func test_the_exit_is_free_for_the_finished_unit_and_not_for_the_next_one() -> void:
	var fixture := MatchFixture.create(self)
	var world := fixture.world
	fixture.clear_units()
	var hangar := fixture.building(&"armored_hangar", 0, Vector2(50, 100))
	for i in 4:
		fixture.building(&"farm", 0, Vector2(20 + 6 * i, 120))
	world.ledger.deposit(0, GameIds.MATERIALS, 5000)
	world.ledger.deposit(0, GameIds.AETHER, 5000)
	# Only aircraft can leave.
	var ring := Rect2i(hangar.footprint()).grow(12)
	world.navigation.set_ground_blocked(ring, true)
	assert_str(world.production.enqueue(hangar, world.catalog.unit(&"heavy_tank"))).is_empty()
	assert_str(world.production.enqueue(hangar, world.catalog.unit(&"interceptor"))).is_empty()
	hangar.production.finish()
	assert_int(world.units.size()).is_equal(0)
	assert_bool(world.production.is_exit_blocked(hangar)).is_true()
	# The last one in the queue comes out at once.
	hangar.production.finish()
	assert_int(world.units.size()).is_equal(1)
	assert_str(world.units[0].data.id).is_equal("interceptor")
