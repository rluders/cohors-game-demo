extends SceneTree
## Eight moments of both flyers in one picture: three hovering, two starting, three in a turn.
## From godot/: godot --fixed-fps 60 --screen 0 --windowed --resolution 1280x720 --path . --script ../.claude/skills/cohors-asset-look/scripts/flight.gd -- out.png
func _initialize() -> void:
	_go.call_deferred()
func _go() -> void:
	var session: Node = root.get_node("GameSession")
	session.ai_enabled = false
	var game: Node = load(session.MATCH_SCENE).instantiate()
	root.add_child(game)
	game.fog.visible = false
	var world = game.world
	var at: Vector2 = world.map.starts[0] + Vector2(20, 14)
	var roc = world.spawn_unit(world.catalog.unit(&"storm_roc"), 0, at)
	var jet = world.spawn_unit(world.catalog.unit(&"interceptor"), 0, at + Vector2(6, 6))
	var camera := Camera3D.new()
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.size = 9.0
	root.add_child(camera)
	camera.make_current()
	for i in 60: await process_frame
	var sheet := Image.create(1600, 800, false, Image.FORMAT_RGB8)
	for shot in 8:
		if shot == 3:
			roc.go_to(at + Vector2(16, 0)); jet.go_to(at + Vector2(22, 6))
		if shot == 5:
			roc.go_to(at + Vector2(16, -16)); jet.go_to(at + Vector2(22, -10))
		for i in 18: await process_frame
		var mid: Vector3 = (roc.global_position + jet.global_position) / 2
		camera.global_transform = Transform3D(Basis.from_euler(Vector3(deg_to_rad(-35.264), PI / 4, 0)), mid)
		camera.translate_object_local(Vector3(0, 0, 40))
		await process_frame
		await RenderingServer.frame_post_draw
		var image := root.get_texture().get_image()
		image.convert(Image.FORMAT_RGB8)
		var h := image.get_height()
		image = image.get_region(Rect2i((image.get_width() - h) / 2, 0, h, h))
		image.resize(400, 400)
		sheet.blit_rect(image, Rect2i(0, 0, 400, 400), Vector2i(shot % 4 * 400, shot / 4 * 400))
	sheet.save_png(OS.get_cmdline_user_args()[0])
	quit()
