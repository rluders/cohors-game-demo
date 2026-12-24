extends GdUnitTestSuite
## GDD: Vision.

# A ridge covers y 56 to 66 at this x.
const SOUTH := Vector2(65, 68)
const NORTH := Vector2(65, 54)


func test_a_ridge_hides_units_and_an_aircraft_reveals_them() -> void:
	var fixture := MatchFixture.create(self)
	var world := fixture.world
	fixture.clear_units()
	fixture.unit(&"marksman", 0, NORTH)
	var enemy := fixture.unit(&"builder", 1, SOUTH)
	enemy.weapon.damage = 0
	fixture.run(0.5)
	assert_bool(world.is_visible_to(0, enemy)).is_false()
	# Over the far edge: from further back, the ridge still hides the ground right behind it.
	fixture.unit(&"interceptor", 0, Vector2(65, 66))
	fixture.run(0.5)
	assert_bool(world.is_visible_to(0, enemy)).is_true()


func test_an_aircraft_above_the_middle_of_a_ridge_sees_both_sides() -> void:
	var fixture := MatchFixture.create(self)
	var world := fixture.world
	fixture.clear_units()
	fixture.unit(&"interceptor", 0, Vector2(65, 61))
	fixture.run(0.5)
	assert_bool(world.is_ground_visible_to(0, Vector2(65, 51))).is_true()
	assert_bool(world.is_ground_visible_to(0, Vector2(65, 71))).is_true()
	# Heights count: the ground at the foot of the ridge is still hidden.
	assert_bool(world.is_ground_visible_to(0, Vector2(65, 67))).is_false()


func test_orders_on_hidden_targets_are_refused() -> void:
	var fixture := MatchFixture.create(self)
	var world := fixture.world
	var unit := fixture.unit(&"infantry", 0, Vector2(60, 90))
	var enemy := fixture.unit(&"warrior", 1, Vector2(110, 90))
	fixture.run(0.5)
	var validator := OrderValidator.new()
	validator.world = world
	var order := Command.create(Command.ATTACK, 0, [unit.entity_id] as Array[int], enemy.entity_id)
	var view := EntityRegistryView.new(world.registry)
	assert_str(validator.validate(order, view)).is_equal(CommandValidator.REASON_TARGET_MISSING)
	fixture.unit(&"interceptor", 0, Vector2(106, 90))
	fixture.run(0.5)
	assert_str(validator.validate(order, view)).is_empty()
