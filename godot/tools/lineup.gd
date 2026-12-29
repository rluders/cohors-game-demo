extends SceneTree
## All given models side by side in the light of the match, and each one alone for measuring. Shows what does not belong
## together: size, brightness, colour, glow. Used by the skill cohors-asset-look.
##
##     godot --path godot --script res://tools/lineup.gd -- <folder> [--raw] <ID=file.glb=height or 0> ...

const PITCH := -35.264
const GAP := 0.8

var _view: SubViewport
var _camera: Camera3D
var _ground: MeshInstance3D


func _initialize() -> void:
	_run.call_deferred(OS.get_cmdline_user_args())


func _run(args: PackedStringArray) -> void:
	var folder := args[0]
	var is_raw := args.has("--raw")  # without the shader of the game
	_build()
	var models: Array[Node3D] = []
	var boxes: Array[AABB] = []
	for arg in args.slice(1):
		if arg.begins_with("--"):
			continue
		var part := arg.split("=")
		var document := GLTFDocument.new()
		var state := GLTFState.new()
		if document.append_from_file(part[1], state) != OK:
			push_error("cannot read " + part[1])
			continue
		var model: Node3D = document.generate_scene(state)
		model.name = part[0]
		_view.add_child(model)
		var box := _measure(model)
		if part[2].to_float() > 0.0:
			model.scale *= part[2].to_float() / box.size.y
			box = _measure(model)
		if not is_raw:
			AssetLook.dress(model, part[0])
		print("SIZE %s %.2f %.2f %.2f" % [part[0], box.size.x, box.size.y, box.size.z])
		model.position -= Vector3(box.get_center().x, box.position.y, box.get_center().z)
		models.append(model)
		boxes.append(box)
	# alone, on nothing
	for i in models.size():
		for other in models.size():
			models[other].visible = i == other
		await _shoot(folder + "/" + models[i].name + ".png", Vector3(0, boxes[i].size.y / 2, 0), boxes[i].size.length() * 1.05, Vector2i(400, 400), false)
	# together, on the ground of the match
	var across := Vector3(1, 0, -1).normalized()  # to the right of the picture
	var along := 0.0
	var top := 0.0
	for i in models.size():
		var reach := (boxes[i].size.x + boxes[i].size.z) * 0.36
		along += reach
		models[i].position += across * along
		models[i].visible = true
		along += reach + GAP
		top = maxf(top, boxes[i].size.y + reach)
	var width := along + GAP
	var high := top * 1.7 + 0.5
	width = maxf(width, high * 1.6)
	var pixels := Vector2i(2400, int(2400.0 * high / width))
	await _shoot(folder + "/lineup.png", across * (along - GAP) / 2 + Vector3(0, top * 0.22, 0), high, pixels, true)
	quit()


func _build() -> void:
	_view = SubViewport.new()
	_view.own_world_3d = true
	_view.transparent_bg = true
	_view.msaa_3d = Viewport.MSAA_4X
	_view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(_view)
	_camera = Camera3D.new()
	_camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	_view.add_child(_camera)
	var stage: Node = load("res://game/core/match.tscn").instantiate()  # its sun and its sky, never a copy of them
	var sun: DirectionalLight3D = stage.find_children("*", "DirectionalLight3D", true, false)[0]
	var world: WorldEnvironment = stage.find_children("*", "WorldEnvironment", true, false)[0]
	_view.add_child(sun.duplicate())
	var air := WorldEnvironment.new()
	air.environment = world.environment.duplicate()
	air.environment.fog_enabled = false
	_view.add_child(air)
	stage.free()
	_ground = MeshInstance3D.new()
	_ground.mesh = PlaneMesh.new()
	(_ground.mesh as PlaneMesh).size = Vector2(400, 400)
	_ground.material_override = VisualRegistry.surface(&"dirt", 4.0)
	_view.add_child(_ground)


func _measure(model: Node3D) -> AABB:
	var box := AABB()
	for mesh: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
		var one := mesh.global_transform * mesh.get_aabb()
		box = one if box.size == Vector3.ZERO else box.merge(one)
	return box


func _shoot(path: String, at: Vector3, high: float, pixels: Vector2i, has_ground: bool) -> void:
	_view.size = pixels
	_ground.visible = has_ground
	_camera.size = high
	_camera.rotation_degrees = Vector3(PITCH, 45, 0)
	_camera.position = at + _camera.basis.z * 60.0
	_camera.far = 200.0
	await create_timer(3.5 if has_ground else 0.2).timeout  # smoke needs a moment to rise
	await RenderingServer.frame_post_draw
	_view.get_texture().get_image().save_png(path)
