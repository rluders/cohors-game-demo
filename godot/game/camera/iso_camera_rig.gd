class_name IsoCameraRig
extends CameraController
## The orthographic isometric camera (GDD: Controls): a Cohors CameraController with a fixed angle. Zoom is the
## visible height of the world, in metres.

const YAW := 45.0
const PITCH := -35.264
const DISTANCE := 150.0
const KEYBOARD_SPEED := 45.0


func _ready() -> void:
	physics_interpolation_mode = PHYSICS_INTERPOLATION_MODE_OFF
	rotation_degrees = Vector3(0, YAW, 0)
	min_zoom = 18.0
	max_zoom = 60.0
	current_zoom = 38.0
	zoom_speed = 4.0
	tween_duration = 0.15
	if camera == null:
		camera = Camera3D.new()
		add_child(camera)
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.size = current_zoom
	camera.near = 1.0
	camera.far = DISTANCE * 3.0
	camera.rotation_degrees = Vector3(PITCH, 0, 0)
	camera.position = camera.basis.z * DISTANCE
	camera.make_current()
	# No edge scrolling until the pointer is known to be over the window.
	window_focused = false
	var window := get_window()
	window.mouse_exited.connect(func() -> void: window_focused = false)


func _process(delta: float) -> void:
	# The keyboard also works while the pointer is elsewhere; the edges and the wheel do not.
	edge_scroll_enabled = window_focused and Settings.value(&"edge_scrolling")
	move_speed = KEYBOARD_SPEED * Settings.value(&"scroll_speed") / 100.0
	handle_movement(delta)
	if window_focused:
		handle_zoom(delta)


func _input(event: InputEvent) -> void:
	if event is InputEventMouseMotion:
		window_focused = true


## The yaw is fixed: the minimap, the briefs and every asset assume it.
func handle_mouse_rotation(_mouse_delta: Vector2) -> void:
	pass
