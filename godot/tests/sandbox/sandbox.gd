extends Node
## Manual test scene: a match without an opponent AI, with resources and one of every unit and building of both
## factions, to look at models, scale and controls. Run it with F6 or
## `godot --path . res://tests/sandbox/sandbox.tscn`.


func _ready() -> void:
	GameSession.ai_enabled = false
	var game: Node = load(GameSession.MATCH_SCENE).instantiate()
	add_child(game)
	GameSession.ai_enabled = true
	var world: MatchWorld = game.world
	for team in GameIds.TEAMS:
		_populate(world, team)


func _populate(world: MatchWorld, team: int) -> void:
	var side := 1.0 if team == GameIds.PLAYER else -1.0
	var start := world.map.starts[team]
	world.ledger.deposit(team, GameIds.MATERIALS, 1000)
	world.ledger.deposit(team, GameIds.AETHER, 1000)
	var slot := 0
	for data in world.catalog.buildings_of(world.factions[team]):
		if not data.is_headquarters():
			var at := world.construction.snap(data, start + Vector2(side * 16, -20 + 10 * slot))
			var building := world.spawn_building(data, team, at)
			building.reservation = world.placement.occupy(Rect2i(building.footprint()))
			world.navigation.set_ground_blocked(Rect2i(building.footprint()), true)
			world.complete_building(building)
			slot += 1
		for i in data.produces.size():
			var unit := world.catalog.unit(data.produces[i])
			var place := start + Vector2(side * (24 + 3 * i), -20 + 10 * slot)
			world.spawn_unit(unit, team, world.navigation.nearest_free(unit.domain, place, 90.0))
