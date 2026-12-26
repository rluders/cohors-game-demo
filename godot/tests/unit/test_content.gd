extends GdUnitTestSuite
## The generated content matches the design tables and is complete.

var _catalog := ContentCatalog.load_default()


func test_every_faction_can_reach_every_unit_without_the_rift_site() -> void:
	for faction in GameIds.FACTIONS:
		var reachable := {_catalog.headquarters_of(faction).id: true}
		for pass_index in 5:
			for data in _catalog.buildings_of(faction):
				if reachable.has(data.requires):
					reachable[data.id] = true
		var produced := {}
		for data in _catalog.buildings_of(faction):
			assert_bool(reachable.has(data.id)).override_failure_message("%s is unreachable" % data.id).is_true()
			for unit in data.produces:
				produced[unit] = true
		assert_int(produced.size()).is_equal(6)


func test_every_scene_loads() -> void:
	for faction in GameIds.FACTIONS:
		for data in _catalog.buildings_of(faction):
			assert_object(load(data.scene_path())).is_not_null()
			for unit in data.produces:
				assert_object(load(_catalog.unit(unit).scene_path())).is_not_null()


func test_the_map_is_symmetric() -> void:
	var map: BattlefieldMap = load("res://content/maps/rift_basin.tres")
	for nodes in [map.materials_nodes, map.aether_nodes, map.starts]:
		for at: Vector2 in nodes:
			assert_bool(nodes.has(Vector2(map.size.x - at.x, at.y))).is_true()
	for areas in [map.water, map.ridges, map.low_walls, map.coastal_pads]:
		for area: Rect2i in areas:
			assert_bool(areas.has(Rect2i(map.size.x - area.end.x, area.position.y, area.size.x, area.size.y))).is_true()


func test_every_damage_type_has_an_impact() -> void:
	var matrix := ContentCatalog.load_default().damage_matrix
	for type: String in matrix.DamageTypes:
		assert_bool(Impacts.SHAPES.has(StringName(type))).override_failure_message("no impact for %s" % type).is_true()
	assert_str(Impacts.shape_of(&"Kinetic", 0.55)).is_equal(Impacts.DEFLECTED)
	assert_str(Impacts.shape_of(&"Kinetic", 0.85)).is_equal("Kinetic")
