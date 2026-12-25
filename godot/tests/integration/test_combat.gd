extends GdUnitTestSuite
## GDD: Combat model, and the time-to-kill table of the unit stat page.

const FIELD := Vector2(70, 100)


# Every row of the published table: attacker, target, hits, seconds. Projectile flight is not part of the table.
func test_time_to_kill(attacker: StringName, target: StringName, hits: int, seconds: float, _test_parameters := [
	[&"infantry", &"warrior", 22, 16.8],
	[&"warrior", &"infantry", 7, 7.2],
	[&"annihilator", &"heavy_tank", 4, 10.8],
	[&"heavy_tank", &"annihilator", 3, 6.0],
	[&"marksman", &"storm_roc", 9, 19.2],
	[&"interceptor", &"storm_roc", 15, 9.1],
	[&"colossus", &"barracks", 4, 13.5],
	[&"warrior", &"command_center", 258, 308.4],
]) -> void:
	var fixture := MatchFixture.create(self)
	fixture.clear_units()
	var shooter := fixture.unit(attacker, 1, FIELD)
	var victim: BaseEntity
	if fixture.world.catalog.building(target) != null:
		victim = fixture.building(target, 0, FIELD + Vector2(6, 0))
	else:
		victim = fixture.unit(target, 0, FIELD + Vector2(1.5, 0))
		victim.weapon.damage = 0
		if victim.weapon is ProjectileAttackComponent:
			victim.weapon.projectile.damage = 0
		victim.brain.give(UnitOrder.hold())
	var damage_events: Array[float] = []
	var clock := [0.0]
	victim.health.on_damage.connect(func(_amount: int) -> void: damage_events.append(clock[0]))
	fixture.run(0.2)
	shooter.brain.give(UnitOrder.on_target(UnitOrder.Type.ATTACK, victim))
	var alive := [true]
	victim.health.on_destroyed.connect(func() -> void: alive[0] = false)
	while alive[0] and clock[0] < seconds + 10.0:
		clock[0] += 1.0 / GameIds.TICKS_PER_SECOND
		fixture.world.step()
	assert_bool(alive[0]).is_false()
	assert_int(damage_events.size()).is_equal(hits)
	assert_float(damage_events[-1] - damage_events[0]).is_equal_approx(seconds, hits / 30.0 + 0.2)


func test_direct_fire_needs_a_line_and_indirect_fire_needs_a_spotter() -> void:
	var fixture := MatchFixture.create(self)
	fixture.clear_units()
	# A ridge covers y 56 to 66 at this x.
	var marksman := fixture.unit(&"marksman", 0, Vector2(65, 55))
	var target := fixture.unit(&"warrior", 1, Vector2(65, 67))
	marksman.brain.give(UnitOrder.hold())
	target.brain.give(UnitOrder.hold())
	fixture.run(4)
	assert_int(target.health.current_health).is_equal(target.data.max_health)
	# A smaller ridge covers x and y 80 to 85.
	var colossus := fixture.unit(&"colossus", 1, Vector2(82.5, 87))
	var tank := fixture.unit(&"heavy_tank", 0, Vector2(82.5, 78))
	tank.brain.give(UnitOrder.hold())
	colossus.brain.give(UnitOrder.hold())
	fixture.run(5)
	assert_int(tank.health.current_health).is_equal(tank.data.max_health)
	fixture.unit(&"storm_roc", 1, Vector2(82.5, 74)).weapon.damage = 0
	fixture.run(8)
	assert_int(tank.health.current_health).is_less(tank.data.max_health)


func test_a_new_unit_defends_itself() -> void:
	var fixture := MatchFixture.create(self)
	fixture.clear_units()
	var soldier := fixture.unit(&"infantry", 0, FIELD)
	var attacker := fixture.unit(&"warrior", 1, FIELD + Vector2(5, 0))
	fixture.run(3)
	assert_int(attacker.health.current_health).is_less(attacker.data.max_health)
	assert_int(soldier.health.current_health).is_less(soldier.data.max_health)


func test_target_layers() -> void:
	var fixture := MatchFixture.create(self)
	fixture.clear_units()
	var interceptor := fixture.unit(&"interceptor", 0, FIELD)
	var tank := fixture.unit(&"heavy_tank", 0, FIELD + Vector2(0, 4))
	var warrior := fixture.unit(&"warrior", 1, FIELD + Vector2(4, 0))
	warrior.weapon.damage = 0
	var roc := fixture.unit(&"storm_roc", 1, FIELD + Vector2(4, 4))
	roc.weapon.damage = 0
	assert_int(fixture.world.combat.try_attack(interceptor, warrior)).is_equal(CombatService.Attack.IMPOSSIBLE)
	assert_int(fixture.world.combat.try_attack(tank, roc)).is_equal(CombatService.Attack.IMPOSSIBLE)


func test_blasts_spare_the_shooters_team() -> void:
	var fixture := MatchFixture.create(self)
	fixture.clear_units()
	var tank := fixture.unit(&"heavy_tank", 0, FIELD)
	var target := fixture.unit(&"warrior", 1, FIELD + Vector2(7, 0))
	var friend := fixture.unit(&"infantry", 0, FIELD + Vector2(7, 1.2))
	target.weapon.damage = 0
	friend.weapon.damage = 0
	fixture.run(0.2)
	tank.brain.give(UnitOrder.on_target(UnitOrder.Type.ATTACK, target))
	fixture.run(4)
	assert_int(target.health.current_health).is_less(target.data.max_health)
	assert_int(friend.health.current_health).is_equal(friend.data.max_health)
