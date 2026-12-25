extends GdUnitTestSuite
## GDD: Abilities and effects, tier 1.

const FIELD := Vector2(70, 100)

var _fixture: MatchFixture
var _world: MatchWorld


func before_test() -> void:
	_fixture = MatchFixture.create(self)
	_world = _fixture.world
	_fixture.clear_units()
	_world.ledger.deposit(1, GameIds.AETHER, 100)


func _warriors(count: int) -> Array[GameUnit]:
	var units: Array[GameUnit] = []
	for i in count:
		units.append(_fixture.unit(&"warrior", 1, FIELD + Vector2(0, 3 * i)))
	return units


# Metres covered in one second, at full speed.
func _pace(unit: GameUnit) -> float:
	var from := unit.ground()
	_fixture.run(1)
	return unit.ground().distance_to(from)


func test_the_effect_and_its_aftermath_leave_no_trace() -> void:
	var units := _warriors(1)
	var speed := units[0].data.speed
	_fixture.give(units[0], UnitOrder.Type.MOVE, FIELD + Vector2(60, 0))
	_fixture.run(1)
	assert_float(_pace(units[0])).is_equal_approx(speed, 0.1)
	assert_str(_world.abilities.use(units)).is_empty()
	_fixture.run(1)
	assert_float(_pace(units[0])).is_equal_approx(speed * 1.2, 0.1)
	assert_float(units[0].weapon.cooldown).is_equal_approx(units[0].data.cooldown * 0.77, 0.001)
	_fixture.run(3)
	assert_str(_world.abilities.effect_on(units[0]).id).is_equal("fatigued")
	assert_float(_pace(units[0])).is_equal_approx(speed * 0.8, 0.1)
	_fixture.run(2)
	assert_object(_world.abilities.effect_on(units[0])).is_null()
	assert_float(units[0].weapon.cooldown).is_equal(units[0].data.cooldown)
	assert_float(_pace(units[0])).is_equal_approx(speed, 0.1)


func test_one_use_is_one_unit_and_one_price() -> void:
	var units := _warriors(10)
	var before := _world.ledger.amount(1, GameIds.AETHER)
	assert_str(_world.abilities.use(units)).is_empty()
	_fixture.run(0.2)
	assert_int(_world.ledger.amount(1, GameIds.AETHER)).is_equal(before - 15)
	assert_int(units.filter(func(u: GameUnit) -> bool: return _world.abilities.effect_on(u) != null).size()).is_equal(1)
	# Twice within a tick reaches two units, not the same one twice.
	_world.abilities.use(units)
	_world.abilities.use(units)
	_fixture.run(0.2)
	assert_int(units.filter(func(u: GameUnit) -> bool: return _world.abilities.effect_on(u) != null).size()).is_equal(3)
	assert_int(_world.ledger.amount(1, GameIds.AETHER)).is_equal(before - 45)


func test_a_refusal_costs_nothing() -> void:
	var units := _warriors(1)
	_world.abilities.use(units)
	_fixture.run(1)
	var before := _world.ledger.amount(1, GameIds.AETHER)
	assert_str(_world.abilities.use(units)).is_equal("Ready in 40 s")
	_world.ledger.spend(1, {GameIds.AETHER: before})
	var other: Array[GameUnit] = [_fixture.unit(&"warrior", 1, FIELD + Vector2(8, 0))]
	assert_str(_world.abilities.use(other)).is_equal("Not enough Aether")
	_fixture.run(0.2)
	assert_float(_world.abilities.cooldown_of(other)).is_equal(0.0)
	assert_object(_world.abilities.effect_on(other[0])).is_null()
	# Two orders that only one can pay for: the second is refused when it is carried out.
	_world.ledger.deposit(1, GameIds.AETHER, 15)
	other.append(_fixture.unit(&"warrior", 1, FIELD + Vector2(12, 0)))
	var refusals: Array[String] = []
	_world.abilities.refused.connect(func(_unit: GameUnit, reason: String) -> void: refusals.append(reason))
	_world.abilities.use(other)
	_world.abilities.use(other)
	_fixture.run(0.2)
	assert_array(refusals).is_equal(["Not enough Aether"])
	assert_int(_world.ledger.amount(1, GameIds.AETHER)).is_equal(0)


func test_an_effect_quickens_attacks_on_units_and_buildings() -> void:
	for target_id: StringName in [&"infantry", &"command_center"]:
		var hits: Array[int] = []
		for with_ability: bool in [false, true]:
			_fixture.clear_units()
			_world.ledger.deposit(1, GameIds.AETHER, 100)
			var units := _warriors(1)
			var target: BaseEntity = _world.headquarters_of(0) if target_id == &"command_center" else _fixture.unit(target_id, 0, FIELD + Vector2(1.5, 0))
			if target is GameUnit:
				target.weapon.damage = 0
				target.health.max_health = 100000
				target.health._ready()
			else:
				units[0].position = Vector3(target.footprint().end.x + 1.0, 0, target.ground().y)
			var count := [0]
			var on_hit := func(_amount: int) -> void: count[0] += 1
			target.health.on_damage.connect(on_hit)
			units[0].brain.give(UnitOrder.on_target(UnitOrder.Type.ATTACK, target))
			_fixture.run(0.5)
			if with_ability:
				_world.abilities.use(units)
			_fixture.run(4)
			target.health.on_damage.disconnect(on_hit)
			hits.append(count[0])
		assert_int(hits[1]).override_failure_message("%s: %s" % [target_id, hits]).is_greater(hits[0])


func test_a_dead_caster_leaves_nothing_behind() -> void:
	var units := _warriors(1)
	_world.abilities.use(units)
	units[0].health.apply_damage(100000)
	_fixture.run(8)
	assert_int(_world.ledger.amount(1, GameIds.AETHER)).is_equal(100)
