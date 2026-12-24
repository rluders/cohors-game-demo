class_name IsoCameraRig
extends CameraController
## The orthographic isometric camera (GDD: Controls). It keeps the Cohors CameraController interface, which the
## minimap and control groups use, and replaces its perspective zoom.

const YAW := 45.0
const PITCH := -35.264
const DISTANCE := 150.0
const KEYBOARD_SPEED := 45.0

var _zoom_tween: Tween


func _ready() -> void:
	physics_interpolation_mode = PHYSICS_INTERPOLATION_MODE_OFF
	rotation_degrees = Vector3(0, YAW, 0)
	min_zoom = 18.0
	max_zoom = 60.0
	current_zoom = 38.0
	zoom_speed = 4.0
	tween_duration = 0.15
	move_speed = KEYBOARD_SPEED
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
	handle_movement(delta)
	if window_focused:
		handle_zoom(delta)


func _input(event: InputEvent) -> void:
	if event is InputEventMouseMotion:
		window_focused = true


## Arrow keys and screen edges. Replaces the Cohors version, which compares the mouse position in canvas units
## with the window size in pixels and so scrolls too early whenever the interface is scaled.
func handle_movement(delta: float) -> void:
	var direction := Input.get_vector("ui_left", "ui_right", "ui_up", "ui_down")
	if window_focused:
		var area := get_viewport().get_visible_rect().size
		var mouse := get_viewport().get_mouse_position()
		direction.x += float(mouse.x > area.x - edge_scroll_margin) - float(mouse.x < edge_scroll_margin)
		direction.y += float(mouse.y > area.y - edge_scroll_margin) - float(mouse.y < edge_scroll_margin)
	if direction.is_zero_approx():
		return
	position += Vector3(direction.x, 0, direction.y).normalized().rotated(Vector3.UP, rotation.y) * move_speed * delta
	clamp_to_map_bounds()


## Visible height of the world, in metres.
func zoom_to(target_zoom: float) -> void:
	current_zoom = clampf(target_zoom, min_zoom, max_zoom)
	if _zoom_tween != null:
		_zoom_tween.kill()
	_zoom_tween = create_tween()
	_zoom_tween.tween_property(camera, "size", current_zoom, tween_duration)


## The yaw is fixed: the minimap, the briefs and every asset assume it.
func handle_mouse_rotation(_mouse_delta: Vector2) -> void:
	pass
