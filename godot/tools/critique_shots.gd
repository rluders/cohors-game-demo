extends SceneTree
## Pictures of a model for an art critique: four straight sides, four sides from the camera of the match, and the true
## size on a 1080 line screen at the zooms of the match. Used by the skill cohors-art-critique.
##
##     godot --path godot --script res://tools/critique_shots.gd -- <file.glb> <folder> [height in metres] [asset id]

const ZOOMS: Array[float] = [18.0, 38.0, 60.0]
const PITCH := -35.264
const GROUND := Color(0.42, 0.35, 0.25)

var _view: SubViewport
var _camera: Camera3D
var _ground: MeshInstance3D
var _model: Node3D
var _box := AABB()


func _initialize() -> void:
	_run.call_deferred(OS.get_cmdline_user_args())


func _run(args: PackedStringArray) -> void:
	var document := GLTFDocument.new()
	var state := GLTFState.new()
	if document.append_from_file(args[0], state) != OK:
		push_error("Godot cannot read the file")
		return quit(1)
	_model = document.generate_scene(state)
	_build()
	_view.add_child(_model)
	if args.size() > 3:
		AssetLook.dress(_model, args[3])  # the shader and effects of the game
	_measure()
	if args.size() > 2 and args[2].to_float() > 0.0:
		_model.scale *= args[2].to_float() / _box.size.y
		_measure()
	_model.position -= Vector3(_box.get_center().x, _box.position.y, _box.get_center().z)
	_measure()
	var span := maxf(_box.size.length(), 0.1)
	for side: Array in [["front", 0], ["right", -90], ["back", 180], ["left", 90]]:
		await _shoot(args[1], "side-" + side[0], side[1] + rad_to_deg(_model.rotation.y), 0.0, span * 1.02, Vector2i(768, 768), false)
		await _shoot(args[1], "game-" + side[0], side[1] + 45, PITCH, span * 1.02, Vector2i(768, 768), false)
	for zoom in ZOOMS:
		# as many lines as the model covers, so that one pixel here is one pixel in the match
		var high := span * 1.3
		await _shoot(args[1], "zoom-%d" % zoom, 45, PITCH, high, Vector2i.ONE * int(ceil(high * 1080.0 / zoom)), true)
	print("SIZE %.2f x %.2f x %.2f m" % [_box.size.x, _box.size.y, _box.size.z])
	quit()


func _build() -> void:
	_view = SubViewport.new()
	_view.own_world_3d = true
	_view.transparent_bg = true
	_view.msaa_3d = Viewport.MSAA_2X
	_view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(_view)
	_camera = Camera3D.new()
	_camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	_view.add_child(_camera)
	var sun := DirectionalLight3D.new()
	sun.light_color = Color(1, 0.92, 0.8)  # sun, sky light and tone of core/match.tscn
	sun.light_energy = 1.25
	sun.shadow_enabled = true
	_camera.add_child(sun)  # the light comes over the shoulder in every picture
	sun.rotation_degrees = Vector3(-30, -35, 0)
	var world := WorldEnvironment.new()
	world.environment = Environment.new()
	world.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	world.environment.ambient_light_color = Color(0.66, 0.74, 0.88)
	world.environment.ambient_light_energy = 0.8
	world.environment.tonemap_mode = Environment.TONE_MAPPER_ACES
	world.environment.tonemap_white = 6.0
	world.environment.tonemap_exposure = 0.92
	_view.add_child(world)
	_ground = MeshInstance3D.new()
	_ground.mesh = PlaneMesh.new()
	(_ground.mesh as PlaneMesh).size = Vector2(200, 200)
	var soil := StandardMaterial3D.new()
	soil.albedo_color = GROUND
	_ground.material_override = soil
	_view.add_child(_ground)


func _measure() -> void:
	_box = AABB()
	for part: MeshInstance3D in _model.find_children("*", "MeshInstance3D", true, false):
		var box := part.global_transform * part.get_aabb()
		_box = box if _box.size == Vector3.ZERO else _box.merge(box)


func _shoot(folder: String, name: String, yaw: float, pitch: float, high: float, size: Vector2i, ground: bool) -> void:
	_ground.visible = ground
	_view.size = size
	_camera.size = high
	_camera.rotation_degrees = Vector3(pitch, yaw, 0)
	_camera.position = _box.get_center() + _camera.basis.z * 60.0
	_camera.far = 200.0
	for i in 4:
		await process_frame
	_view.get_texture().get_image().save_png("%s/%s.png" % [folder, name])
