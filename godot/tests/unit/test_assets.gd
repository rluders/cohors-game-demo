extends GdUnitTestSuite
## Every model, approved or preview, follows the asset conventions (godot/assets/README.md). Passes while there are
## no models.

# Roof overhangs, banners and barrels may pass the footprint by this much, in metres.
const OVERHANG := 1.0
# A person is much narrower from front to back than from side to side.
const MIN_FILL_BUILDING := 0.6
const MIN_FILL_UNIT := 0.4
# A hull is about three times as long as it is wide.
const MIN_BEAM_SHIP := 0.25

var _catalog := ContentCatalog.load_default()


func test_models_are_registered_and_fit() -> void:
	var footprints := {}
	var ships: Array[String] = []
	for faction in GameIds.FACTIONS:
		for data in _catalog.buildings_of(faction):
			footprints[data.asset_id.to_lower()] = Vector2(data.footprint)
			for id in data.produces:
				var unit := _catalog.unit(id)
				footprints[unit.asset_id.to_lower()] = Vector2.ONE * unit.radius * 3.0
				if unit.domain == GameIds.WATER:
					ships.append(unit.asset_id.to_lower())
	for root in VisualRegistry.ROOTS:
		# Git does not keep a folder while it is empty.
		if DirAccess.dir_exists_absolute(root + "models"):
			for folder in DirAccess.get_directories_at(root + "models"):
				assert_bool(footprints.has(folder)).override_failure_message("%s is not an asset id of the game" % folder).is_true()
				var path := "%smodels/%s/%s.glb" % [root, folder, folder]
				assert_bool(ResourceLoader.exists(path)).override_failure_message("%s is missing" % path).is_true()
				if footprints.has(folder) and ResourceLoader.exists(path):
					var fill := MIN_FILL_UNIT if folder.contains("-unit-") else MIN_FILL_BUILDING
					_check(path, footprints[folder], fill, MIN_BEAM_SHIP if folder in ships else fill)


func test_every_type_has_something_to_show() -> void:
	for faction in GameIds.FACTIONS:
		for data in _catalog.buildings_of(faction):
			assert_int(auto_free(VisualRegistry.building(data)).get_child_count()).is_greater(0)
			assert_object(SelectionPanel.picture_of(data)).is_not_null()
		for data in _catalog.units_of(faction):
			assert_int(auto_free(VisualRegistry.unit(data)).get_child_count()).is_greater(0)
			assert_object(SelectionPanel.picture_of(data)).is_not_null()


func test_models_share_one_shader() -> void:
	for root in VisualRegistry.ROOTS:
		if not DirAccess.dir_exists_absolute(root + "models"):
			continue
		for folder in DirAccess.get_directories_at(root + "models"):
			var model: Node3D = auto_free(load("%smodels/%s/%s.glb" % [root, folder, folder]).instantiate())
			AssetLook.dress(model, folder)
			for mesh: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
				var material := mesh.get_active_material(0) as ShaderMaterial
				assert_object(material).override_failure_message("%s: %s has no shared shader" % [folder, mesh.name]).is_not_null()
				if material != null:
					assert_object(material.shader).is_same(AssetLook.SHADER)


func _check(path: String, footprint: Vector2, min_fill: float, min_width: float) -> void:
	var model: Node3D = auto_free(load(path).instantiate())
	add_child(model)
	var bounds := AABB()
	for mesh: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
		var box := mesh.global_transform * mesh.get_aabb()
		bounds = box if bounds.size == Vector3.ZERO else bounds.merge(box)
	var message := "%s: bounds %s for a footprint of %s m" % [path, bounds, footprint]
	assert_float(bounds.size.x).override_failure_message(message).is_between(footprint.x * min_width, footprint.x + 2 * OVERHANG)
	assert_float(bounds.size.z).override_failure_message(message).is_between(footprint.y * min_fill, footprint.y + 2 * OVERHANG)
	assert_float(bounds.position.y).override_failure_message(message + ": the pivot is not on the ground").is_between(-0.3, 0.3)
	var center := bounds.get_center()
	assert_float(Vector2(center.x, center.z).length()).override_failure_message(message + ": the pivot is not centred").is_less(OVERHANG)


func test_dead_trees_stand_only_where_nobody_walks() -> void:
	var map: BattlefieldMap = load("res://content/maps/rift_basin.tres")
	var spots := MapView.tree_spots(map, RandomNumberGenerator.new())
	assert_int(spots.size()).is_greater(10)
	for at in spots:
		assert_bool(map.ridges.any(func(area: Rect2i) -> bool: return Rect2(area).has_point(at))).is_true()
