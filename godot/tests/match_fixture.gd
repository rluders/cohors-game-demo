class_name MatchFixture
extends RefCounted
## A headless match that tests step by hand: no menu, no HUD, no AI unless asked for.

var world: MatchWorld


static func create(suite: GdUnitTestSuite, ai_teams: Array[int] = [], map: BattlefieldMap = null) -> MatchFixture:
	var fixture := MatchFixture.new()
	fixture.world = suite.auto_free(load("res://game/core/match_world.tscn").instantiate())
	suite.add_child(fixture.world)
	# Only now: a node switches its callbacks on when it enters the tree.
	fixture.world.set_physics_process(false)
	var factions := {GameIds.PLAYER: GameIds.DOMINION, GameIds.ENEMY: GameIds.CLANS}
	fixture.world.start(map if map != null else load("res://content/maps/rift_basin.tres"), factions, ai_teams)
	return fixture


func run(seconds: float) -> void:
	for i in roundi(seconds * GameIds.TICKS_PER_SECOND):
		if not world.is_over:
			world.step()


## Steps until `condition` holds and returns the seconds it took, or -1 after `limit` seconds.
func run_until(condition: Callable, limit: float) -> float:
	for i in roundi(limit * GameIds.TICKS_PER_SECOND):
		if condition.call():
			return float(i) / GameIds.TICKS_PER_SECOND
		world.step()
	return -1.0


func unit(id: StringName, team: int, at: Vector2) -> GameUnit:
	return world.spawn_unit(world.catalog.unit(id), team, at)


## A finished building, without paying or building it.
func building(id: StringName, team: int, center: Vector2) -> GameBuilding:
	var data := world.catalog.building(id)
	var created := world.spawn_building(data, team, center)
	created.reservation = world.placement.occupy(Rect2i(created.footprint()))
	world.navigation.set_ground_blocked(Rect2i(created.footprint()), true)
	world.complete_building(created)
	return created


func workers(team: int) -> Array[GameUnit]:
	return world.units.filter(func(u: GameUnit) -> bool: return u.team == team and u.data.is_worker())


func give(target: GameUnit, type: UnitOrder.Type, at: Vector2) -> void:
	target.brain.give(UnitOrder.to_point(type, at))


## Removes the starting workers, so that only what a test adds acts.
func clear_units() -> void:
	for existing in world.units.duplicate():
		kill(existing)


## Beyond rescue, soldiers too.
static func kill(victim: GameUnit) -> void:
	victim.health.apply_damage(100000)
	if victim.is_down():
		victim.downed.finish_damage = 0
		victim.health.apply_damage(1)
