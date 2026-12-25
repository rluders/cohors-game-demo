extends GdUnitTestSuite
## GDD: Upgrades.

const M := GameIds.MATERIALS
const A := GameIds.AETHER
const FIELD := Vector2(70, 100)

var _fixture: MatchFixture
var _world: MatchWorld


func before_test() -> void:
	_fixture = MatchFixture.create(self)
	_world = _fixture.world
	_fixture.clear_units()
	for team in GameIds.TEAMS:
		_world.ledger.deposit(team, M, 1000)
		_world.ledger.deposit(team, A, 1000)


func _own(id: StringName, team: int) -> void:
	_world.upgrades.complete(team, _world.catalog.upgrade(id))


func _pace(unit: GameUnit) -> float:
	_fixture.give(unit, UnitOrder.Type.MOVE, unit.ground() + Vector2(60, 0))
	_fixture.run(1)
	var from := unit.ground()
	_fixture.run(1)
	return unit.ground().distance_to(from)


func test_a_later_unit_equals_one_that_was_alive() -> void:
	var before := _fixture.unit(&"warrior", 1, FIELD)
	var data := before.data
	before.health.apply_damage(50)
	_own(&"tempered_alloy", 1)
	_own(&"brutal_momentum", 1)
	var after := _fixture.unit(&"warrior", 1, FIELD + Vector2(0, 20))
	assert_int(after.health.max_health).is_equal(roundi(data.max_health * 1.12))
	assert_int(after.health.current_health).is_equal(after.health.max_health)
	assert_int(before.health.max_health).is_equal(after.health.max_health)
	assert_int(before.health.current_health).is_equal(after.health.max_health - 50)
	assert_float(_pace(before)).is_equal_approx(data.speed * 1.1, 0.1)
	assert_float(_pace(after)).is_equal_approx(data.speed * 1.1, 0.1)


func test_weapons_change_for_their_own_unit_only() -> void:
	var marksman := _fixture.unit(&"marksman", 0, FIELD)
	var infantry := _fixture.unit(&"infantry", 0, FIELD + Vector2(0, 5))
	_own(&"advanced_ballistics", 0)
	assert_int(marksman.weapon.damage).is_equal(roundi(marksman.data.damage * 1.15))
	assert_float(marksman.weapon.attack_range).is_equal(marksman.data.attack_range)
	assert_int(infantry.weapon.damage).is_equal(infantry.data.damage)
	assert_float(infantry.weapon.attack_range).is_equal_approx(infantry.data.attack_range * 1.05, 0.001)


func test_siege_resonance_adds_damage_to_buildings_only() -> void:
	var hits := {}
	for is_upgraded: bool in [false, true]:
		if is_upgraded:
			_own(&"siege_resonance", 1)
		for target_id: StringName in [&"barracks", &"heavy_tank"]:
			_fixture.clear_units()
			var target: BaseEntity
			if target_id == &"barracks":
				target = _fixture.building(target_id, 0, FIELD + Vector2(0.0, -20 if is_upgraded else 20))
			else:
				target = _fixture.unit(target_id, 0, FIELD)
				target.weapon.damage = 0
			var colossus := _fixture.unit(&"colossus", 1, target.ground() + Vector2(9, 0))
			var first := [0]
			target.health.on_damage.connect(func(amount: int) -> void: first[0] = first[0] if first[0] > 0 else amount)
			colossus.brain.give(UnitOrder.on_target(UnitOrder.Type.ATTACK, target))
			assert_float(_fixture.run_until(func() -> bool: return first[0] > 0, 15)).is_greater(0.0)
			hits["%s %s" % [target_id, is_upgraded]] = first[0]
	assert_float(float(hits["barracks true"]) / hits["barracks false"]).is_equal_approx(1.15, 0.02)
	assert_int(hits["heavy_tank true"]).is_equal(hits["heavy_tank false"])


func test_capacitors_make_abilities_cheaper() -> void:
	var tank := _fixture.unit(&"heavy_tank", 0, FIELD)
	assert_int(_world.abilities.cost_of(tank)[A]).is_equal(25)
	_own(&"stabilized_capacitors", 0)
	assert_int(_world.abilities.cost_of(tank)[A]).is_equal(22)
	var before := _world.ledger.amount(0, A)
	_world.abilities.use([tank] as Array[GameUnit])
	_fixture.run(0.2)
	assert_int(_world.ledger.amount(0, A)).is_equal(before - 22)


func test_research_pays_waits_and_is_bought_once() -> void:
	var upgrade := _world.catalog.upgrade(&"advanced_ballistics")
	var first := _fixture.building(&"barracks", 0, FIELD)
	var second := _fixture.building(&"barracks", 0, FIELD + Vector2(0, 14))
	var before := _world.ledger.amount(0, M)
	var supply := _world.ledger.supply_used(0)
	assert_str(_world.production.research(first, upgrade)).is_empty()
	assert_str(_world.production.research(second, upgrade)).is_equal("In progress")
	assert_int(_world.ledger.amount(0, M)).is_equal(before - upgrade.cost_materials)
	_fixture.run(upgrade.seconds - 1)
	assert_int(_world.ledger.supply_used(0)).is_equal(supply)
	assert_bool(_world.upgrades.owns(0, upgrade)).is_false()
	_fixture.run(2)
	assert_bool(_world.upgrades.owns(0, upgrade)).is_true()
	assert_bool(_world.upgrades.owns(1, upgrade)).is_false()
	assert_str(_world.production.research(second, upgrade)).is_equal("Researched")
	assert_int(_world.ledger.amount(0, M)).is_equal(before - upgrade.cost_materials)
	assert_int(_world.units.size()).is_equal(0)


func test_cancel_refunds_and_a_lost_building_does_not() -> void:
	var upgrade := _world.catalog.upgrade(&"advanced_ballistics")
	var first := _fixture.building(&"barracks", 0, FIELD)
	var second := _fixture.building(&"barracks", 0, FIELD + Vector2(0, 14))
	var before := [_world.ledger.amount(0, M), _world.ledger.amount(0, A)]
	_world.production.enqueue(first, _world.catalog.unit(&"infantry"))
	_world.production.research(first, upgrade)
	assert_array(_world.production.queue_of(first)).is_equal([_world.catalog.unit(&"infantry"), upgrade])
	_world.production.cancel(first, 1)
	_world.production.cancel(first, 0)
	assert_array([_world.ledger.amount(0, M), _world.ledger.amount(0, A)]).is_equal(before)
	assert_str(_world.production.research(first, upgrade)).is_empty()
	first.health.apply_damage(100000)
	assert_int(_world.ledger.amount(0, M)).is_equal(before[0] - upgrade.cost_materials)
	assert_str(_world.production.research(second, upgrade)).is_empty()
