extends GdUnitTestSuite
## GDD: Vision, Memory.

const HERE := Vector2(96, 119)
const AWAY := Vector2(96, 90)

var _fixture: MatchFixture
var _world: MatchWorld


func before_test() -> void:
	_fixture = MatchFixture.create(self)
	_world = _fixture.world
	_fixture.clear_units()


func test_an_enemy_out_of_sight_is_remembered_and_the_minimap_shows_where_it_was() -> void:
	var enemy := _idle(&"warrior", 1, HERE)
	var hidden := _idle(&"marksman", 1, Vector2(150, 96))
	var scout := _idle(&"infantry", 0, HERE + Vector2(-6, 0))
	_fixture.run(1)
	_walk_away(scout)
	enemy.global_position.x += 25
	_fixture.run(1)
	assert_bool(_world.is_visible_to(0, enemy)).is_false()
	assert_bool(_world.memory.remembers(0, enemy)).is_true()
	assert_bool(_world.memory.remembers(0, hidden)).is_false()
	assert_array(_world.memory.soldiers_of_enemies(0)).contains_exactly([_world.catalog.unit(&"warrior")])
	var seen_at: Vector2 = _world.vision.team_memory.get_sighting(0, enemy.entity_id)["position"]
	assert_float(seen_at.distance_to(HERE)).is_less(2.0)
	# Back at the place, it sees that nobody is there.
	scout.global_position = Vector3(HERE.x - 6, 0, HERE.y)
	_fixture.run(1)
	assert_bool(_world.memory.remembers(0, enemy)).is_false()


func test_a_death_in_the_fog_stays_unknown_and_one_in_sight_does_not() -> void:
	var enemy := _idle(&"warrior", 1, HERE)
	var other := _idle(&"warrior", 1, HERE + Vector2(0, 3))
	var scout := _idle(&"infantry", 0, HERE + Vector2(-6, 0))
	_fixture.run(1)
	other.health.apply_damage(100000)
	_fixture.run(0.5)
	assert_int(_world.memory.soldiers_of_enemies(0).size()).is_equal(1)
	_walk_away(scout)
	_fixture.run(1)
	enemy.health.apply_damage(100000)
	_fixture.run(1)
	assert_int(_world.memory.soldiers_of_enemies(0).size()).is_equal(1)


func test_units_are_forgotten_after_a_while_and_buildings_are_not() -> void:
	# The rules are shared by every match, so only this memory gets the short time.
	var usual := _world.catalog.rules.memory_seconds
	_world.catalog.rules.memory_seconds = 5
	_world.memory = MemoryService.new(_world)
	_world.catalog.rules.memory_seconds = usual
	var enemy := _idle(&"warrior", 1, HERE)
	var building := _fixture.building(&"war_forge", 1, HERE + Vector2(0, 6))
	var scout := _idle(&"infantry", 0, HERE + Vector2(-4, 0))
	_fixture.run(1)
	_walk_away(scout)
	_fixture.run(3)
	assert_bool(_world.memory.remembers(0, enemy)).is_true()
	_fixture.run(4)
	assert_bool(_world.memory.remembers(0, enemy)).is_false()
	assert_bool(_world.memory.remembers(0, building)).is_true()


func test_a_loss_makes_the_place_dangerous_for_its_own_team_only() -> void:
	_idle(&"infantry", 0, HERE).health.apply_damage(100000)
	assert_float(_world.memory.danger(0, HERE)).is_greater(0.5)
	assert_float(_world.memory.danger(1, HERE)).is_equal(0.0)
	assert_float(_world.memory.danger(0, HERE + Vector2(20, 0))).is_equal(0.0)
	_fixture.run(_world.catalog.rules.danger_seconds + 2)
	assert_float(_world.memory.danger(0, HERE)).is_equal(0.0)


# Straight to a place from where it sees nothing: walking there would take most of the test.
func _walk_away(unit: GameUnit) -> void:
	unit.global_position = Vector3(AWAY.x, 0, AWAY.y)


func _idle(id: StringName, team: int, at: Vector2) -> GameUnit:
	var unit := _fixture.unit(id, team, at)
	unit.brain.give(UnitOrder.hold())
	unit.weapon.damage = 0
	return unit
