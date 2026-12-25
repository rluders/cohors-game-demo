class_name PlacementController
extends Node3D
## The building ghost: follows the mouse on the grid, shows whether the spot is valid, and places on click.

signal finished
signal refused(reason: String)

const VALID := Color(0.3, 0.9, 0.4, 0.45)
const INVALID := Color(0.95, 0.25, 0.2, 0.45)

var _world: MatchWorld
var _builders: Array[GameUnit] = []
var _data: BuildingData
var _ghost: MeshInstance3D
var _label: Label3D
var _model: Node3D
var _center := Vector2.ZERO
var _problem := ""


func setup(world: MatchWorld) -> void:
	_world = world
	_ghost = MeshInstance3D.new()
	_ghost.mesh = BoxMesh.new()
	var material := StandardMaterial3D.new()
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_ghost.material_override = material
	_ghost.physics_interpolation_mode = PHYSICS_INTERPOLATION_MODE_OFF
	add_child(_ghost)
	_label = Label3D.new()
	_label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	_label.no_depth_test = true
	_label.pixel_size = 0.02
	_label.position.y = 6
	_label.font_size = 48
	_label.outline_size = 14
	_ghost.add_child(_label)
	cancel()


func is_active() -> bool:
	return _data != null


func begin(data: BuildingData, builders: Array[GameUnit]) -> void:
	_data = data
	_builders = builders
	(_ghost.mesh as BoxMesh).size = Vector3(data.footprint.x, 0.1, data.footprint.y)
	if _model != null:
		_model.queue_free()
	_model = VisualRegistry.building(data)
	for mesh: GeometryInstance3D in _model.find_children("*", "GeometryInstance3D", true, false):
		mesh.material_overlay = _ghost.material_override
		mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_ghost.add_child(_model)
	_ghost.visible = true
	set_process(true)
	set_process_input(true)


func cancel() -> void:
	var was_active := _data != null
	_data = null
	_ghost.visible = false
	set_process(false)
	set_process_input(false)
	if was_active:
		finished.emit()


func _process(_delta: float) -> void:
	var camera := get_viewport().get_camera_3d()
	var hit: Variant = PickingService3D.new(camera).screen_to_world(get_viewport().get_mouse_position())
	if hit == null:
		return
	_center = _world.construction.snap(_data, Vector2(hit.x, hit.z))
	_problem = _world.construction.problem(GameIds.PLAYER, _data, _center)
	_ghost.position = Vector3(_center.x, 0.1, _center.y)
	(_ghost.material_override as StandardMaterial3D).albedo_color = VALID if _problem.is_empty() else INVALID
	_label.text = _problem if not _problem.is_empty() else _data.display_name


# _input, so that the click neither selects nor orders anything.
func _input(event: InputEvent) -> void:
	if event.is_action_pressed("command") or event.is_action_pressed("pause_match"):
		get_viewport().set_input_as_handled()
		cancel()
	elif event.is_action_pressed("select") and get_viewport().gui_get_hovered_control() == null:
		get_viewport().set_input_as_handled()
		_place()


func _place() -> void:
	_problem = _world.construction.problem(GameIds.PLAYER, _data, _center)
	if not _problem.is_empty():
		refused.emit(_problem)
		return
	var site := _world.construction.place(GameIds.PLAYER, _data, _center)
	Sound.play(&"ui_place")
	for builder in _builders:
		if is_instance_valid(builder) and builder.is_alive():
			builder.brain.give(UnitOrder.on_target(UnitOrder.Type.BUILD, site))
	cancel()
