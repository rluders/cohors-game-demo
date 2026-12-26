extends GdUnitTestSuite
## GDD: Suppression. The wall of the last test covers x 86 to 87 and y 90 to 94.

const FIELD := Vector2(96, 119)

var _fixture: MatchFixture


func before_test() -> void:
	_fixture = MatchFixture.create(self)
	_fixture.clear_units()


func test_four_riflemen_get_a_soldier_under_fire_and_one_does_not() -> void:
	var victim := _target(&"marksman", FIELD)
	var first := _rifleman(FIELD + Vector2(6, 0), victim)
	_fixture.run(6)
	assert_bool(_is_under_fire(victim)).is_false()
	var squad: Array[GameUnit] = [first]
	for i in [-1, 1, 2]:
		squad.append(_rifleman(FIELD + Vector2(6, 1.5 * i), victim))
	var seconds := _fixture.run_until(_is_under_fire.bind(victim), 5)
	assert_float(seconds).is_between(0.5, 3.0)
	assert_float(victim.weapon.cooldown).is_greater(victim.data.cooldown)
	assert_str(_fixture.world.abilities.effect_on(victim).id).is_equal("under_fire")
	for soldier in squad:
		soldier.health.apply_damage(100000)
	assert_float(_fixture.run_until(func() -> bool: return not _is_under_fire(victim), 5)).is_between(0.5, 3.0)
	assert_float(victim.weapon.cooldown).is_equal_approx(victim.data.cooldown, 0.001)
	assert_object(_fixture.world.abilities.effect_on(victim)).is_null()


func test_near_misses_count_and_friends_and_vehicles_are_spared() -> void:
	var victim := _target(&"marksman", FIELD)
	var near := _target(&"warrior", FIELD + Vector2(0, 1.5))
	var far := _target(&"marksman", FIELD + Vector2(0, -4))
	var tank := _target(&"colossus", FIELD + Vector2(-6, 0))
	var shooter := _rifleman(FIELD + Vector2(6, 0), victim)
	var field := _fixture.world.suppression.field
	assert_float(_fixture.run_until(func() -> bool: return field.get_suppression(victim.entity_id) > 0.0, 3)).is_greater_equal(0.0)
	assert_float(field.get_suppression(near.entity_id)).is_equal_approx(field.get_suppression(victim.entity_id) / 2.0, 0.001)
	assert_float(field.get_suppression(far.entity_id)).is_equal(0.0)
	assert_float(field.get_suppression(shooter.entity_id)).is_equal(0.0)
	assert_bool(field.is_tracked(tank.entity_id)).is_false()


func test_a_blast_gets_the_soldiers_around_it_under_fire() -> void:
	var victim := _target(&"infantry", FIELD, 0)
	var friend_of_shooter := _target(&"warrior", FIELD + Vector2(0, 1.5))
	var mortar := _target(&"colossus", FIELD + Vector2(9, 0))
	# Its own shots would suppress the neighbour of the target.
	victim.weapon.suppression = 0.0
	mortar.brain.give(UnitOrder.on_target(UnitOrder.Type.ATTACK, victim))
	assert_float(_fixture.run_until(_is_under_fire.bind(victim), 8)).is_greater_equal(0.0)
	assert_float(_fixture.world.suppression.field.get_suppression(friend_of_shooter.entity_id)).is_equal(0.0)


func test_a_wall_keeps_suppression_away() -> void:
	var victim := _target(&"infantry", Vector2(85.4, 92))
	for i in 4:
		_rifleman(Vector2(91, 90.5 + i), victim)
	_fixture.run(5)
	assert_int(victim.health.current_health).is_less(victim.health.max_health)
	assert_bool(_is_under_fire(victim)).is_false()


func _is_under_fire(unit: GameUnit) -> bool:
	return _fixture.world.suppression.is_under_fire(unit)


## Stands still, does no harm and lives long enough.
func _target(id: StringName, at: Vector2, team := 1) -> GameUnit:
	var unit := _fixture.unit(id, team, at)
	unit.brain.give(UnitOrder.hold())
	unit.weapon.damage = 0
	if unit.weapon is ProjectileAttackComponent:
		unit.weapon.projectile.damage = 0
	return unit


func _rifleman(at: Vector2, victim: GameUnit) -> GameUnit:
	var unit := _fixture.unit(&"infantry", 0, at)
	unit.weapon.damage = 1
	unit.brain.give(UnitOrder.on_target(UnitOrder.Type.ATTACK, victim))
	return unit
