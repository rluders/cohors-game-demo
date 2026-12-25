class_name BenchArmies
## Two armies that fight over the Rift Site for as long as a benchmark needs them.

const MIX := {
	GameIds.DOMINION: [&"infantry", &"infantry", &"marksman", &"heavy_tank"],
	GameIds.CLANS: [&"warrior", &"warrior", &"annihilator", &"colossus"],
}


static func place(world: MatchWorld, team: int, size: int) -> void:
	var mix: Array = MIX[world.factions[team]]
	var site := world.map.rift_site
	var side := -1.0 if team == GameIds.PLAYER else 1.0
	for i in size:
		var data := world.catalog.unit(mix[i % mix.size()])
		var at := site + Vector2(side * (22 + 3 * (i / 15)), 3 * (i % 15) - 21)
		var unit := world.spawn_unit(data, team, world.navigation.nearest_free(data.domain, at))
		# Nobody dies, so the load stays the same for the whole measurement.
		unit.health.max_health = 1000000
		unit.health._ready()
		unit.brain.give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, site - Vector2(side * 10, 0)))
