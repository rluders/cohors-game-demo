extends GdUnitTestSuite
## Sounds follow the match and have their recipes (GDD: Audio). The files are made by tools/build_audio.py and may be
## missing, so these tests bring their own.

var _heard: Array[StringName] = []


func before_test() -> void:
	_heard.clear()
	Sound.played.connect(_on_played)


func after_test() -> void:
	Sound.played.disconnect(_on_played)
	Sound.stop_all()
	Sound._variants.clear()
	await get_tree().process_frame


func test_every_sound_the_game_asks_for_has_a_recipe() -> void:
	var catalog := ContentCatalog.load_default()
	var recipes := FileAccess.get_file_as_string("res://tools/build_audio.py")
	var events: Array[StringName] = [&"ui_click", &"ui_refused", &"ui_place", &"ui_alert", &"ui_news", &"impact_deflected",
		&"death_infantry", &"death_vehicle", &"rift_captured", &"ambience_rift"]
	for type in GameIds.RESOURCES:
		events.append(&"harvest_" + type)
	for faction in GameIds.FACTIONS:
		events.append_array([&"collapse_" + faction, &"build_done_" + faction, &"produce_done_" + faction] as Array[StringName])
		for unit in catalog.units_of(faction):
			events.append(&"weapon_%s_fire" % unit.id)
			events.append(&"impact_" + unit.damage_type.to_lower())
	for event in events:
		assert_bool(recipes.contains('"%s": ' % event)).override_failure_message("%s has no recipe" % event).is_true()
	assert_object(Sound.stream_of(&"no_such_event")).is_null()


func test_a_fight_in_view_is_heard_and_one_in_the_fog_is_not() -> void:
	var beep := AudioStreamWAV.new()
	beep.data = PackedByteArray([0, 64, 0, 64])
	for event in [&"weapon_infantry_fire", &"weapon_warrior_fire", &"death_infantry", &"impact_melee"]:
		Sound._variants[event] = [beep] as Array[AudioStream]
	var fixture := MatchFixture.create(self)
	fixture.clear_units()
	var camera: Camera3D = auto_free(Camera3D.new())
	add_child(camera)
	camera.look_at_from_position(Vector3(46, 40, 106), Vector3(46, 0, 82))
	camera.make_current()
	var sounds: MatchSounds = auto_free(MatchSounds.new())
	add_child(sounds)
	sounds.setup(fixture.world)
	var hidden := fixture.unit(&"warrior", GameIds.ENEMY, Vector2(60, 60))
	assert_float(Sound.loudness_at(hidden.global_position)).is_greater(0.2)
	fixture.run(1.0)
	hidden.health.apply_damage(100000)
	assert_array(_heard).is_empty()
	fixture.unit(&"warrior", GameIds.ENEMY, Vector2(39, 98))
	fixture.unit(&"infantry", GameIds.PLAYER, Vector2(33, 98))
	fixture.run(3.0)
	assert_array(_heard).contains([&"weapon_infantry_fire"])
	camera.queue_free()


func test_the_view_decides_how_loud_a_place_is() -> void:
	var camera: Camera3D = auto_free(Camera3D.new())
	add_child(camera)
	camera.look_at_from_position(Vector3(60, 30, 80), Vector3(60, 0, 60))
	camera.make_current()
	assert_float(Sound.loudness_at(Vector3(60, 0, 60))).is_equal_approx(1.0, 0.01)
	assert_float(Sound.loudness_at(Vector3(75, 0, 60))).is_between(0.3, 0.95)
	assert_float(Sound.loudness_at(Vector3(200, 0, 60))).is_equal(0.0)


func _on_played(event: StringName) -> void:
	_heard.append(event)
