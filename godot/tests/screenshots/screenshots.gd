extends Node
## Takes the screenshots of the documentation, so that they can be renewed after the game changes. Every picture is
## a staged moment in the real match scene. Opens a window for about two minutes:
## `godot --path . --disable-vsync --max-fps 60 res://tests/screenshots/screenshots.tscn`
## Add `-- combat fog` to take only those.

const FOLDER := "res://../website/public/screenshots/"
const QUALITY := 0.85
const SIZE := Vector2i(1920, 1080)
const MATCH_SCENE := preload("res://game/core/match.tscn")

var _game: Node
var _world: MatchWorld


func _ready() -> void:
	VisualRegistry.shows_preview_models = false
	await _use_primary_screen()
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(FOLDER))
	var shots := {
		"menu": _menu, "opening": _opening, "economy": _economy, "construction": _construction,
		"production": _production, "clans": _clans, "upgrades": _upgrades, "fog": _fog, "fog-air": _fog_air, "combat": _combat, "abilities": _abilities, "slam": _slam, "settings": _settings, "groups": _groups, "memory": _memory, "cover": _cover, "suppression": _suppression, "downed": _downed, "impacts": _impacts, "hits": _hits,
		"destruction": _destruction, "rift-site": _rift_site, "domains": _domains, "ai-match": _ai_match,
	}
	# The pictures show the defaults, and leave the settings of this computer alone.
	Settings._values = Settings.DEFAULTS.duplicate()
	Settings._apply()
	var wanted := OS.get_cmdline_user_args()
	for shot: String in shots:
		if wanted.is_empty() or shot in wanted:
			await shots[shot].call()
			await _save(shot)
			_close()
	get_tree().quit()


# From here, because some desktops ignore the options for the screen and the position at the start.
func _use_primary_screen() -> void:
	await _wait(0.5)
	DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)
	DisplayServer.window_set_current_screen(DisplayServer.get_primary_screen())
	DisplayServer.window_set_size(SIZE)
	await _wait(0.5)


# --- Moments ------------------------------------------------------------------------------------------------

func _menu() -> void:
	_game = load(GameSession.MENU_SCENE).instantiate()
	add_child(_game)
	await _wait(0.5)


func _settings() -> void:
	await _menu()
	_game.add_child(SettingsPanel.new())
	await _wait(0.3)


func _opening() -> void:
	await _open(GameIds.DOMINION)
	_look(Vector2(24, 92), 38)
	await _wait(4.0)


func _economy() -> void:
	await _open(GameIds.DOMINION)
	_building(&"depot", 0, Vector2(37, 86))
	for i in 4:
		var worker := _world.spawn_unit(_world.catalog.worker_of(GameIds.DOMINION), 0, Vector2(24 + 2 * i, 84))
		worker.brain.give(UnitOrder.on_target(UnitOrder.Type.GATHER, _world.resource_nodes[i % 2]))
	_select(_units(0).slice(0, 1))
	_look(Vector2(26, 83), 24)
	await _wait(9.0)


func _construction() -> void:
	await _open(GameIds.DOMINION)
	_enrich()
	var data := _world.catalog.building(&"barracks")
	var site := _world.construction.place(0, data, _world.construction.snap(data, Vector2(38, 92)))
	for worker in _units(0).slice(0, 3):
		worker.brain.give(UnitOrder.on_target(UnitOrder.Type.BUILD, site))
	await _run(7.0)
	_select(_units(0).slice(3))
	_ghost(&"farm", Vector2(36, 104))
	_look(Vector2(34, 96), 28)
	await _wait(1.0)


func _production() -> void:
	await _open(GameIds.DOMINION)
	_enrich()
	_building(&"farm", 0, Vector2(12, 108))
	var barracks := _building(&"barracks", 0, Vector2(38, 92))
	for id: StringName in [&"infantry", &"infantry", &"marksman", &"infantry"]:
		_world.production.enqueue(barracks, _world.catalog.unit(id))
	barracks.production.set_rally_point(Vector2(47, 100))
	await _run(16.0)
	_select([barracks])
	_look(Vector2(38, 95), 26)
	await _wait(1.0)


func _clans() -> void:
	await _open(GameIds.CLANS)
	_enrich()
	_building(&"war_hall", 0, Vector2(38, 90))
	_building(&"war_forge", 0, Vector2(39, 104))
	_squad(&"warrior", 5, 0, Vector2(28, 108))
	_select(_units(0).slice(0, 1))
	_look(Vector2(30, 97), 38)
	await _wait(2.0)


func _groups() -> void:
	await _open(GameIds.DOMINION)
	_squad(&"infantry", 6, 0, Vector2(34, 92))
	_squad(&"marksman", 3, 0, Vector2(34, 100))
	_squad(&"heavy_tank", 2, 0, Vector2(42, 96))
	await _wait(0.5)
	for group: Array in [[1, &"infantry"], [2, &"marksman"], [3, &"heavy_tank"]]:
		_select(_units(0).filter(func(u: GameUnit) -> bool: return u.data.id == group[1]))
		_game.selection.save_control_group(group[0])
	_look(Vector2(36, 96), 34)
	await _wait(1.0)


func _upgrades() -> void:
	await _open(GameIds.CLANS)
	_enrich()
	var forge := _building(&"war_forge", 0, Vector2(39, 100))
	_world.upgrades.complete(0, _world.catalog.upgrade(&"tempered_alloy"))
	_world.production.research(forge, _world.catalog.upgrade(&"brutal_momentum"))
	_world.production.enqueue(forge, _world.catalog.unit(&"warrior"))
	_squad(&"warrior", 6, 0, Vector2(45, 103))
	await _run(12.0)
	_select([forge])
	_look(Vector2(40, 102), 26)
	await _wait(1.0)


func _fog() -> void:
	await _open(GameIds.DOMINION)
	_squad(&"marksman", 4, 0, Vector2(60, 72))
	_squad(&"warrior", 4, 1, Vector2(66, 50))
	_select(_units(0).slice(4))
	_look(Vector2(66, 60), 30)
	await _wait(1.5)


# The same place with an aircraft above the ridge.
func _fog_air() -> void:
	await _fog()
	var scout := _world.spawn_unit(_world.catalog.unit(&"interceptor"), 0, Vector2(68, 57))
	_select([scout])
	await _wait(1.0)


# The aircraft has seen the warriors and is gone again: the minimap keeps their marks.
func _memory() -> void:
	await _fog_air()
	for unit in _units(0):
		if unit.data.id == &"interceptor":
			unit.global_position = Vector3(30, unit.data.altitude, 96)
			unit.brain.stop()
	await _wait(1.5)


func _combat() -> void:
	await _armies()
	await _wait(1.9)


func _cover() -> void:
	await _open(GameIds.DOMINION)
	_enrich()
	_select(_squad(&"infantry", 6, 0, Vector2(83, 95)))
	_squad(&"annihilator", 3, 1, Vector2(92, 95))
	_look(Vector2(88, 95), 18)
	await _wait(3.0)


# The Annihilators in the open come under fire, the riflemen behind the wall do not.
func _suppression() -> void:
	await _open(GameIds.DOMINION)
	_enrich()
	_squad(&"infantry", 8, 0, Vector2(83, 95))
	_squad(&"annihilator", 3, 1, Vector2(91, 95))
	_look(Vector2(88, 95), 15)
	await _wait(3.4)


# One soldier has been helped up, the other two still wait.
func _downed() -> void:
	await _open(GameIds.DOMINION)
	_enrich()
	var squad := _squad(&"infantry", 4, 0, Vector2(92, 104))
	_look(Vector2(92, 104), 13)
	await _wait(0.5)
	for soldier in squad.slice(1):
		soldier.health.apply_damage(100000)
	_select(squad.slice(0, 1))
	await _wait(4.5)


func _abilities() -> void:
	await _open(GameIds.CLANS)
	_enrich()
	var warriors := _squad(&"warrior", 6, 0, Vector2(92, 104))
	_select(warriors)
	_look(Vector2(94, 104), 18)
	await _wait(0.6)
	for i in 3:
		_world.abilities.use(warriors)
		await _wait(0.2)
	await _wait(0.6)


# One row for each shape, from its first moment to its last.
func _impacts() -> void:
	await _open(GameIds.DOMINION)
	_enrich()
	for x in [66, 80]:
		_squad(&"interceptor", 2, 0, Vector2(x, 122))
	_look(Vector2(74, 116), 15)
	await _wait(0.4)
	var row := 0
	for type: StringName in Impacts.SHAPES:
		var impacts := Impacts.new()
		_game.add_child(impacts)
		impacts.set_process(false)
		var material: ShaderMaterial = impacts.multimesh.mesh.surface_get_material(0)
		material.set_shader_parameter("now", 0.0)
		for moment in 5:
			var along := Vector3(1, 0, -1) * (moment - 2) * 2.0
			var down := Vector3(1, 0, 1) * (row - 3) * 1.75
			impacts._now = -(0.08 + moment * 0.2) * float(Impacts.SHAPES[type][1])
			impacts.play(type, Vector3(73, 1.2, 115) + along + down, Vector3(1, 0, -1))
		row += 1
	await _wait(0.1)


# A fight with every damage type in it.
func _hits() -> void:
	await _open(GameIds.DOMINION)
	_enrich()
	_squad(&"infantry", 6, 0, Vector2(72, 116))
	_squad(&"marksman", 3, 0, Vector2(70, 120))
	_squad(&"heavy_tank", 2, 0, Vector2(68, 112))
	_squad(&"warrior", 6, 1, Vector2(77, 114))
	_squad(&"annihilator", 3, 1, Vector2(82, 118))
	_squad(&"storm_roc", 1, 1, Vector2(80, 112))
	_squad(&"colossus", 1, 1, Vector2(85, 113))
	_look(Vector2(76, 116), 17)
	await _wait(2.6)


func _slam() -> void:
	await _open(GameIds.CLANS)
	_enrich()
	var colossus := _squad(&"colossus", 1, 0, Vector2(86, 106))
	_squad(&"infantry", 6, 1, Vector2(94, 104))
	var tank := _squad(&"heavy_tank", 1, 1, Vector2(92, 111))[0]
	var hunter := _squad(&"annihilator", 1, 0, Vector2(84, 112))
	_look(Vector2(91, 108), 20)
	_select(colossus)
	await _wait(0.4)
	_world.abilities.use(hunter, tank)
	await _wait(0.3)
	_world.abilities.use(colossus, null, Vector2(94, 105))
	await _wait(0.35)


func _destruction() -> void:
	await _open(GameIds.DOMINION)
	var burning := _building(&"barracks", 0, Vector2(80, 98))
	var doomed := _building(&"depot", 0, Vector2(93, 110))
	var tank := _world.spawn_unit(_world.catalog.unit(&"heavy_tank"), 0, Vector2(84, 108))
	_squad(&"infantry", 4, 0, Vector2(76, 109))
	_look(Vector2(86, 105), 26)
	await _wait(0.5)
	burning.health.apply_damage(burning.data.max_health * 75 / 100)
	await _wait(3.0)
	tank.health.apply_damage(99999)
	doomed.health.apply_damage(99999)
	await _wait(0.4)


func _rift_site() -> void:
	await _open(GameIds.DOMINION)
	_squad(&"infantry", 5, 0, Vector2(91, 100))
	_look(Vector2(96, 96), 30)
	var captured := [false]
	_world.rift_site.captured.connect(func(_team: int) -> void: captured[0] = true)
	while not captured[0]:
		await get_tree().process_frame
	await _wait(0.12)


func _domains() -> void:
	await _open(GameIds.DOMINION)
	_building(&"coastal_shipyard", 0, _world.construction.snap(_world.catalog.building(&"coastal_shipyard"), Vector2(23, 29)))
	for i in 3:
		_world.spawn_unit(_world.catalog.unit(&"patrol_cutter"), 0, Vector2(33 + 7 * i, 19))
	_world.spawn_unit(_world.catalog.unit(&"interceptor"), 0, Vector2(30, 33))
	_world.spawn_unit(_world.catalog.unit(&"interceptor"), 0, Vector2(37, 31))
	_world.spawn_unit(_world.catalog.unit(&"heavy_tank"), 0, Vector2(24, 40))
	_look(Vector2(33, 28), 30)
	await _wait(2.0)


func _ai_match() -> void:
	await _open(GameIds.DOMINION, true)
	_world.commanders.append(AiCommander.new(_world, GameIds.PLAYER))
	await _run(420.0)
	_look(_world.map.starts[0] + Vector2(8, 4), 46)
	await _wait(1.0)


# --- Staging ------------------------------------------------------------------------------------------------

func _open(faction: StringName, with_ai := false) -> void:
	GameSession.player_faction = faction
	GameSession.ai_enabled = with_ai
	_game = MATCH_SCENE.instantiate()
	add_child(_game)
	_world = _game.world
	# The real mouse must not move the view.
	_game.camera_rig.set_process(false)
	_game.camera_rig.set_process_input(false)
	await _wait(0.5)


func _close() -> void:
	remove_child(_game)
	_game.queue_free()
	GameSession.ai_enabled = true


func _armies() -> void:
	await _open(GameIds.DOMINION)
	_squad(&"infantry", 6, 0, Vector2(84, 108))
	_squad(&"marksman", 3, 0, Vector2(80, 112))
	_squad(&"heavy_tank", 2, 0, Vector2(86, 114))
	_squad(&"warrior", 6, 1, Vector2(103, 108))
	_squad(&"annihilator", 3, 1, Vector2(107, 112))
	_squad(&"colossus", 1, 1, Vector2(108, 107))
	_look(Vector2(95, 111), 21)
	var mine := _units(0).filter(func(u: GameUnit) -> bool: return not u.data.is_worker())
	for unit in _world.units:
		if not unit.data.is_worker():
			unit.brain.give(UnitOrder.to_point(UnitOrder.Type.ATTACK_MOVE, Vector2(95, 110)))
	_select(mine)


func _enrich() -> void:
	_world.ledger.add_capacity(0, 2000)
	_world.ledger.deposit(0, GameIds.MATERIALS, 1500)
	_world.ledger.deposit(0, GameIds.AETHER, 400)


func _building(id: StringName, team: int, center: Vector2) -> GameBuilding:
	var building := _world.spawn_building(_world.catalog.building(id), team, center)
	building.reservation = _world.placement.occupy(Rect2i(building.footprint()))
	_world.navigation.set_ground_blocked(Rect2i(building.footprint()), true)
	_world.complete_building(building)
	return building


func _squad(id: StringName, count: int, team: int, at: Vector2) -> Array[GameUnit]:
	var squad: Array[GameUnit] = []
	var data := _world.catalog.unit(id)
	for i in count:
		var place := at + Vector2(i % 3, i / 3) * (data.radius * 2.0 + 0.8)
		squad.append(_world.spawn_unit(data, team, _world.navigation.nearest_free(data.domain, place)))
	return squad


func _units(team: int) -> Array:
	return _world.units.filter(func(u: GameUnit) -> bool: return u.team == team)


func _select(entities: Array) -> void:
	var ids: Array[int] = []
	for entity: BaseEntity in entities:
		ids.append(entity.entity_id)
	_game.selection.select_ids(ids)


# The ghost follows the mouse; here it is put where the picture needs it.
func _ghost(id: StringName, at: Vector2) -> void:
	var placement: PlacementController = _game.placement
	var data := _world.catalog.building(id)
	placement.begin(data, [])
	placement.set_process(false)
	var center := _world.construction.snap(data, at)
	var problem := _world.construction.problem(0, data, center)
	placement._ghost.position = Vector3(center.x, 0.1, center.y)
	placement._ghost.material_override.albedo_color = placement.VALID if problem.is_empty() else placement.INVALID
	placement._label.text = data.display_name if problem.is_empty() else problem


func _look(at: Vector2, zoom: float) -> void:
	_game.camera_rig.position = _game.camera_rig.centering_position(Vector3(at.x, 0, at.y))
	_game.camera_rig.camera.size = zoom


## Match time without waiting for it.
func _run(seconds: float) -> void:
	for i in roundi(seconds * GameIds.TICKS_PER_SECOND):
		_world.step()
		if i % 100 == 0:
			await get_tree().process_frame


func _wait(seconds: float) -> void:
	await get_tree().create_timer(seconds).timeout


func _save(shot: String) -> void:
	await RenderingServer.frame_post_draw
	var path := ProjectSettings.globalize_path(FOLDER + shot + ".webp")
	var error := get_viewport().get_texture().get_image().save_webp(path, true, QUALITY)
	print("%s: %s" % [shot, error_string(error)])
