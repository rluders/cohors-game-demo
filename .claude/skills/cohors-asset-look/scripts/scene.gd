extends SceneTree
## godot --screen 0 --windowed --resolution 1600x900 --path godot --script <this file> -- <folder for the pictures>
## Both bases side by side, and a fight between them, from the camera of the match.
const DOM := [&"command_center", &"barracks", &"farm", &"depot", &"armored_hangar", &"coastal_shipyard"]
const CLN := [&"war_hall", &"war_forge", &"warehouse", &"war_engine_foundry", &"sky_roost", &"tide_forge"]
var camera: Camera3D
func _initialize() -> void:
	_go.call_deferred()
func _shoot(name: String, at: Vector2, size: float) -> void:
	camera.size = size
	camera.rotation_degrees = Vector3(-35.264, 45, 0)
	camera.position = Vector3(at.x, 0, at.y) + camera.basis.z * 80.0
	camera.make_current()
	for i in 3: await process_frame
	await RenderingServer.frame_post_draw
	root.get_texture().get_image().save_png(OS.get_cmdline_user_args()[0] + "/scene-%s.png" % name)
func _go() -> void:
	var session: Node = root.get_node("GameSession")
	session.ai_enabled = false
	var game: Node = load(session.MATCH_SCENE).instantiate()
	root.add_child(game)
	for layer in game.find_children("*", "CanvasLayer", true, false): layer.visible = false
	game.fog.visible = false
	var world = game.world
	var middle: Vector2 = (world.map.starts[0] + world.map.starts[1]) / 2
	camera = Camera3D.new()
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.far = 300
	root.add_child(camera)
	var dom := 0 if world.factions[0] == GameIds.DOMINION else 1
	var spots := {dom: world.map.starts[dom] + Vector2(14, -34), 1 - dom: world.map.starts[1 - dom] + Vector2(-14, -34)}
	for old in world.buildings.duplicate(): old.visible = false
	for team in 2:
		var ids: Array = DOM if team == dom else CLN
		for i in 6:
			var visual := VisualRegistry.building(world.catalog.building(ids[i]))
			visual.position = Vector3(spots[team].x + (i % 3 - 1) * 10.5, 0, spots[team].y + (i / 3 - 0.5) * 11.0)
			root.add_child(visual)
	var armies := {dom: [&"infantry", &"infantry", &"infantry", &"marksman", &"engineer", &"heavy_tank", &"interceptor"],
			1 - dom: [&"warrior", &"warrior", &"warrior", &"annihilator", &"annihilator", &"storm_roc", &"warrior"]}
	var front: Vector2 = world.map.starts[0] + Vector2(26, 14)
	for team in 2:
		for i in armies[team].size():
			var side := -1.0 if team == dom else 1.0
			world.spawn_unit(world.catalog.unit(armies[team][i]), team, front + Vector2(side * (3.6 + 2.4 * (i / 4)), (i % 4 - 1.5) * 2.4))
	await create_timer(0.7).timeout
	for frame in 4:
		await _shoot("fight%d" % frame, front, 13.0)
		await create_timer(0.8).timeout
	await _shoot("dominion", spots[dom], 27.0)
	await _shoot("clans", spots[1 - dom], 27.0)
	quit()
