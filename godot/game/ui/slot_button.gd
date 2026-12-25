class_name SlotButton
extends Button
## A square of the command card, the production queue or a group: a picture with a key, a cost and a health or
## progress bar. An empty socket when nothing is assigned.

const LOCKED_TINT := Color(0.42, 0.42, 0.46)

var _picture: TextureRect
var _lock: TextureRect
var _key: Label
var _count: Label
var _costs: HBoxContainer
var _bar: ProgressBar
var _sweep: Control
var _sweep_ratio := 0.0


static func create(side: float) -> SlotButton:
	var slot := SlotButton.new()
	slot.theme_type_variation = &"SlotButton"
	slot.custom_minimum_size = Vector2(side, side)
	slot.focus_mode = Control.FOCUS_NONE
	slot.clip_contents = true
	slot._picture = slot._add_picture(5.0)
	slot._lock = slot._add_picture(side * 0.3)
	slot._lock.texture = UiTheme.icon(&"lock")
	slot._key = Label.new()
	slot._key.theme_type_variation = &"NumberLabel"
	slot._key.add_theme_font_size_override("font_size", 16)
	slot._key.add_theme_constant_override("outline_size", 6)
	slot._key.position = Vector2(8, 4)
	slot.add_child(slot._key)
	slot._count = Label.new()
	slot._count.theme_type_variation = &"NumberLabel"
	slot._count.add_theme_font_size_override("font_size", 16)
	slot._count.add_theme_constant_override("outline_size", 6)
	slot._count.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	slot.add_child(slot._count)
	slot._count.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	slot._count.offset_top = 4
	slot._count.offset_right = -8
	slot._sweep = Control.new()
	slot._sweep.mouse_filter = Control.MOUSE_FILTER_IGNORE
	slot._sweep.draw.connect(slot._draw_sweep)
	slot.add_child(slot._sweep)
	slot._sweep.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT, Control.PRESET_MODE_MINSIZE, 5)
	slot._costs = HBoxContainer.new()
	slot._costs.add_theme_constant_override("separation", 1)
	slot._costs.alignment = BoxContainer.ALIGNMENT_CENTER
	slot._costs.mouse_filter = Control.MOUSE_FILTER_IGNORE
	slot.add_child(slot._costs)
	slot._costs.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
	slot._costs.offset_top = -26
	slot._costs.offset_bottom = -4
	slot._bar = ProgressBar.new()
	slot._bar.show_percentage = false
	slot._bar.max_value = 1.0
	slot._bar.step = 0.0
	slot._bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	slot.add_child(slot._bar)
	slot._bar.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
	slot._bar.offset_left = 6
	slot._bar.offset_right = -6
	slot._bar.offset_top = -15
	slot._bar.offset_bottom = -5
	slot.clear()
	return slot


## Shows an empty socket.
func clear() -> void:
	disabled = true
	tooltip_text = ""
	shortcut = null
	_picture.texture = null
	_lock.visible = false
	_key.text = ""
	_count.text = ""
	_bar.visible = false
	set_sweep(0.0)
	set_cost({})


func set_picture(texture: Texture2D, inset := 5.0) -> void:
	_picture.texture = texture
	_picture.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT, Control.PRESET_MODE_MINSIZE, inset)


func set_key(key: Key, is_shortcut: bool) -> void:
	_key.text = Settings.key_name(key)
	if is_shortcut:
		var event := InputEventKey.new()
		event.physical_keycode = key
		shortcut = Shortcut.new()
		shortcut.events = [event]
		shortcut_in_tooltip = false


## How many units the slot stands for, opposite the key.
func set_count(count: int) -> void:
	_count.text = "×%d" % count


## `problem` is why the slot cannot be used now; empty when it can.
func set_problem(problem: String, is_locked: bool, is_cooling := false) -> void:
	disabled = not problem.is_empty()
	_lock.visible = is_locked
	_picture.modulate = LOCKED_TINT if disabled and not is_cooling else Color.WHITE


func set_cost(cost: Dictionary, missing: StringName = &"") -> void:
	for child in _costs.get_children():
		_costs.remove_child(child)
		child.queue_free()
	for type: StringName in cost:
		if cost[type] <= 0:
			continue
		var image := TextureRect.new()
		image.texture = UiTheme.icon(type)
		image.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		image.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		image.custom_minimum_size = Vector2(13, 13)
		image.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_costs.add_child(image)
		var amount := Label.new()
		amount.text = str(cost[type])
		amount.add_theme_font_size_override("font_size", 16)
		amount.add_theme_constant_override("outline_size", 6)
		if type == missing:
			amount.add_theme_color_override("font_color", UiPalette.DANGER)
		_costs.add_child(amount)


## Shows a bar from 0 to 1. Health takes its colour from the amount.
func set_bar(ratio: float, is_health: bool) -> void:
	_bar.visible = true
	_bar.value = ratio
	if is_health:
		_bar.add_theme_stylebox_override("fill", UiTheme.bar_fill(health_color(ratio)))


## Darkens the part of the slot that is still cooling down, clockwise from the top; 0 is ready.
func set_sweep(ratio: float) -> void:
	if not is_equal_approx(ratio, _sweep_ratio):
		_sweep_ratio = ratio
		_sweep.queue_redraw()


func _draw_sweep() -> void:
	if _sweep_ratio < 0.01:
		return
	var center := _sweep.size / 2
	var points := PackedVector2Array([center])
	var steps := maxi(2, ceili(_sweep_ratio * 32))
	for i in steps + 1:
		# From the point on the circle out to the edge of the square.
		var direction := Vector2.from_angle(-PI / 2 - TAU * _sweep_ratio * i / steps)
		points.append(center + direction * center.x / maxf(absf(direction.x), absf(direction.y)))
	_sweep.draw_colored_polygon(points, Color(0.0, 0.01, 0.03, 0.62))


static func health_color(ratio: float) -> Color:
	return UiPalette.HEALTHY if ratio > 0.6 else (UiPalette.WARNING if ratio > 0.3 else UiPalette.DANGER)


func _add_picture(inset: float) -> TextureRect:
	var image := TextureRect.new()
	image.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	image.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	image.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(image)
	image.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT, Control.PRESET_MODE_MINSIZE, inset)
	return image
