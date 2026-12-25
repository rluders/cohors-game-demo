extends GdUnitTestSuite
## GDD: Abilities and effects.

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
	# A lane without walls, long enough for the whole run.
	var units := _one(&"warrior", 1, Vector2(60, 118))
	var speed := units[0].data.speed
	_fixture.give(units[0], UnitOrder.Type.MOVE, Vector2(130, 118))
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


func _enemy(id: StringName, at: Vector2) -> GameUnit:
	var unit := _fixture.unit(id, 0, at)
	unit.weapon.damage = 0
	if unit.weapon is ProjectileAttackComponent:
		unit.weapon.projectile.damage = 0
	unit.brain.give(UnitOrder.hold())
	return unit


func _one(id: StringName, team: int, at: Vector2) -> Array[GameUnit]:
	var unit := _fixture.unit(id, team, at)
	unit.weapon.stance = UnitStances.Stance.PASSIVE
	return [unit] as Array[GameUnit]


func test_a_harpoon_closes_in_and_holds_a_vehicle() -> void:
	var tank := _enemy(&"heavy_tank", FIELD)
	var hunters := _one(&"annihilator", 1, FIELD + Vector2(18, 0))
	hunters.append(_fixture.unit(&"annihilator", 1, FIELD + Vector2(26, 0)))
	_fixture.run(0.2)
	assert_str(_world.abilities.use(hunters, tank)).is_equal("Needs a visible enemy vehicle")
	_fixture.unit(&"builder", 1, FIELD + Vector2(5, 0))
	_fixture.run(0.2)
	for unit in hunters:
		unit.brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, unit.ground() + Vector2(0, 1)))
		unit.weapon.damage = 0
		unit.weapon.projectile.damage = 0
	var health := tank.health.current_health
	assert_str(_world.abilities.use(hunters, tank)).is_empty()
	assert_int(hunters[0].brain.order.type).is_equal(UnitOrder.Type.ABILITY)
	assert_int(hunters[1].brain.order.type).is_equal(UnitOrder.Type.MOVE)
	assert_int(_world.ledger.amount(1, GameIds.AETHER)).is_equal(100)
	assert_float(_fixture.run_until(func() -> bool: return _world.abilities.effect_on(tank) != null, 10)).is_greater(0.5)
	assert_int(_world.ledger.amount(1, GameIds.AETHER)).is_equal(80)
	assert_int(health - tank.health.current_health).is_equal(_world.catalog.damage_matrix.resolve(35, "Piercing", "Heavy"))
	# It went on with what it was doing.
	assert_int(hunters[0].brain.order.type).is_equal(UnitOrder.Type.MOVE)
	_fixture.give(tank, UnitOrder.Type.MOVE, FIELD - Vector2(40, 0))
	_fixture.run(0.4)
	var held := tank.ground()
	_fixture.run(0.5)
	assert_float(tank.ground().distance_to(held)).is_less(0.05)
	_fixture.run(2)
	assert_float(tank.ground().distance_to(held)).is_greater(1.0)


func test_a_harpoon_refuses_people_and_lost_targets() -> void:
	var soldier := _enemy(&"infantry", FIELD)
	var hunters := _one(&"annihilator", 1, FIELD + Vector2(6, 0))
	_fixture.run(0.2)
	assert_str(_world.abilities.use(hunters, soldier)).is_equal("Works on vehicles only")
	assert_str(_world.abilities.use(hunters)).is_equal("Needs a visible enemy vehicle")
	var tank := _enemy(&"heavy_tank", FIELD + Vector2(6, 7))
	_fixture.run(0.2)
	assert_str(_world.abilities.use(hunters, tank)).is_empty()
	tank.health.apply_damage(100000)
	_fixture.run(2)
	assert_int(_world.ledger.amount(1, GameIds.AETHER)).is_equal(100)
	assert_float(_world.abilities.cooldown_of(hunters)).is_equal(0.0)


func test_a_mark_raises_piercing_damage_and_reveals() -> void:
	_world.ledger.deposit(0, GameIds.AETHER, 100)
	var shooters := _one(&"marksman", 0, FIELD)
	var target := _fixture.unit(&"colossus", 1, FIELD + Vector2(10, 0))
	target.weapon.damage = 0
	target.weapon.projectile.damage = 0
	target.brain.give(UnitOrder.hold())
	_fixture.run(0.2)
	assert_str(_world.abilities.use(shooters, target)).is_empty()
	_fixture.run(0.3)
	var multiplier: float = _world.catalog.damage_matrix.get_multiplier("Piercing", target.data.armor_class)
	assert_int(target.health.apply_damage(100, target.entity_id, &"Piercing")).is_equal(roundi(100 * multiplier * 1.15))
	assert_int(target.health.apply_damage(100, target.entity_id, &"Kinetic")).is_equal(_world.catalog.damage_matrix.resolve(100, "Kinetic", target.data.armor_class))
	shooters[0].health.apply_damage(100000)
	# The dead leave the tree at the end of the frame, and see until then.
	await get_tree().process_frame
	_fixture.run(6)
	assert_int(target.health.apply_damage(100, target.entity_id, &"Piercing")).is_equal(roundi(100 * multiplier))
	assert_bool(_world.is_visible_to(0, target)).is_true()
	_fixture.run(3)
	assert_bool(_world.is_visible_to(0, target)).is_false()


func test_a_volley_suppresses_the_enemies_in_its_area() -> void:
	_world.ledger.deposit(0, GameIds.AETHER, 100)
	var shooters := _one(&"infantry", 0, FIELD)
	var near := _fixture.unit(&"warrior", 1, FIELD + Vector2(8, 2))
	var far := _fixture.unit(&"warrior", 1, FIELD + Vector2(8, 9))
	var friend := _enemy(&"infantry", FIELD + Vector2(7, 0))
	for unit: GameUnit in [near, far]:
		unit.weapon.damage = 0
		unit.brain.give(UnitOrder.hold())
	_fixture.run(0.2)
	assert_str(_world.abilities.use(shooters, null, FIELD + Vector2(8, 0))).is_empty()
	_fixture.run(0.3)
	assert_str(_world.abilities.effect_on(near).id).is_equal("suppressed")
	assert_float(near.weapon.cooldown).is_equal_approx(near.data.cooldown * 1.25, 0.001)
	assert_object(_world.abilities.effect_on(far)).is_null()
	assert_object(_world.abilities.effect_on(friend)).is_null()


func test_different_effects_multiply_and_leave_no_trace() -> void:
	_world.ledger.deposit(0, GameIds.AETHER, 100)
	var warriors := _one(&"warrior", 1, FIELD)
	warriors[0].weapon.damage = 0
	var shooters := _one(&"infantry", 0, FIELD + Vector2(6, 0))
	shooters[0].weapon.damage = 0
	_fixture.run(0.2)
	_world.abilities.use(warriors)
	_world.abilities.use(shooters, null, FIELD)
	_fixture.run(0.3)
	assert_int(_world.abilities.effects_on(warriors[0]).size()).is_equal(2)
	assert_float(warriors[0].weapon.cooldown).is_equal_approx(warriors[0].data.cooldown * 0.77 * 1.25, 0.001)
	_fixture.run(9)
	assert_float(warriors[0].weapon.cooldown).is_equal(warriors[0].data.cooldown)
	assert_object(warriors[0].health.damage_types).is_same(_world.catalog.damage_matrix)


func test_a_slam_hits_buildings_at_their_edge() -> void:
	var barracks := _fixture.building(&"barracks", 0, FIELD)
	var near := _enemy(&"infantry", FIELD + Vector2(8, 0))
	var colossi := _one(&"colossus", 1, FIELD + Vector2(14, 0))
	colossi[0].brain.give(UnitOrder.to_point(UnitOrder.Type.MOVE, colossi[0].ground()))
	_fixture.run(0.1)
	var before := [barracks.health.current_health, near.health.current_health]
	assert_str(_world.abilities.use(colossi, null, FIELD + Vector2(6.5, 0))).is_empty()
	_fixture.run(0.2)
	var matrix := _world.catalog.damage_matrix
	assert_int(before[0] - barracks.health.current_health).is_equal(matrix.resolve(100, "Siege", "Fortified"))
	assert_int(before[1] - near.health.current_health).is_equal(mini(before[1], matrix.resolve(45, "Explosive", "Light")))
