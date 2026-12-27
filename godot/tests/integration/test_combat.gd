extends GdUnitTestSuite
## GDD: Combat model, and the time-to-kill table of the unit stat page.

const FIELD := Vector2(70, 100)


# Every row of the published table: attacker, target, hits, seconds. Projectile flight is not part of the table.
func test_time_to_kill(attacker: StringName, target: StringName, hits: int, seconds: float, _test_parameters := [
	[&"infantry", &"warrior", 23, 17.6],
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
	if victim is GameUnit and victim.downed != null:
		victim.downed.downed.connect(func(_source: int) -> void: alive[0] = false)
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


# The wall covers x 86 to 87 and y 90 to 94.
func test_a_wall_protects_from_the_front_and_not_from_the_flank() -> void:
	var fixture := MatchFixture.create(self)
	fixture.clear_units()
	var soldier := fixture.unit(&"infantry", 0, Vector2(85.4, 92))
	var front := fixture.unit(&"annihilator", 1, Vector2(93, 92))
	var flank := fixture.unit(&"annihilator", 1, Vector2(85.4, 85.5))
	var tank := fixture.unit(&"heavy_tank", 1, Vector2(93, 92))
	var cover := fixture.world.cover
	assert_float(cover.exposure(front, soldier)).is_equal(0.0)
	assert_float(cover.exposure(flank, soldier)).is_equal(1.0)
	assert_float(cover.exposure(soldier, tank)).is_equal(1.0)
	assert_int(cover.reduce(20, front, soldier)).is_equal(10)
	assert_int(cover.reduce(20, flank, soldier)).is_equal(20)


func test_riflemen_take_separate_places_in_cover() -> void:
	var fixture := MatchFixture.create(self)
	fixture.clear_units()
	var enemy := fixture.unit(&"annihilator", 1, Vector2(90, 92))
	enemy.brain.give(UnitOrder.hold())
	enemy.weapon.damage = 0
	enemy.weapon.projectile.damage = 0
	var squad: Array[GameUnit] = [fixture.unit(&"infantry", 0, Vector2(83.5, 90.5)), fixture.unit(&"infantry", 0, Vector2(83.5, 93.5))]
	var holding := fixture.unit(&"infantry", 0, Vector2(83.5, 92))
	holding.brain.give(UnitOrder.hold())
	fixture.run(3)
	for soldier in squad:
		assert_float(fixture.world.cover.exposure(enemy, soldier)).is_less(0.5)
	assert_float(squad[0].ground().distance_to(squad[1].ground())).is_greater(0.8)
	assert_float(holding.ground().distance_to(Vector2(83.5, 92))).is_less(0.3)
	assert_int(enemy.health.current_health).is_less(enemy.data.max_health)
	assert_bool(squad[0].brain.is_in_cover()).is_true()
	fixture.give(squad[0], UnitOrder.Type.MOVE, Vector2(80, 92))
	assert_bool(squad[0].brain.is_in_cover()).is_false()


func test_a_blast_reaches_the_wall_of_a_building() -> void:
	var fixture := MatchFixture.create(self)
	fixture.clear_units()
	var tank := fixture.unit(&"heavy_tank", 0, FIELD)
	var barracks := fixture.building(&"barracks", 1, FIELD + Vector2(12, 0))
	# Beside the wall, and further from the centre than the blast reaches.
	var target := fixture.unit(&"warrior", 1, Vector2(barracks.footprint().position.x - 0.5, FIELD.y))
	target.weapon.damage = 0
	assert_float(target.ground().distance_to(barracks.ground())).is_greater(tank.data.blast_radius)
	fixture.run(0.2)
	tank.brain.give(UnitOrder.on_target(UnitOrder.Type.ATTACK, target))
	fixture.run(2)
	assert_int(barracks.health.current_health).is_less(barracks.data.max_health)


func test_no_place_in_cover_is_inside_a_building() -> void:
	var fixture := MatchFixture.create(self)
	fixture.clear_units()
	var enemy := fixture.unit(&"annihilator", 1, Vector2(90, 92))
	var soldier := fixture.unit(&"infantry", 0, Vector2(83.5, 92))
	var place := fixture.world.cover.take_place(soldier, enemy)
	assert_float(place.x).is_between(84.0, 86.0)
	# A building now stands on that side of the wall.
	fixture.world.navigation.set_ground_blocked(Rect2i(84, 88, 2, 8), true)
	place = fixture.world.cover.take_place(soldier, enemy)
	assert_bool(place == Vector2.INF or fixture.world.navigation.is_free(GameIds.GROUND, place)).is_true()
