class_name SettingsPanel
extends Control
## The settings screen (GDD: Interface), over the main menu or the paused match. Every row works with the mouse alone.

signal closed

const ROW_HEIGHT := 46.0
const TITLES := {
	&"volume": "Volume", &"interface_volume": "Interface sounds",
	&"interface_scale": "Interface size", &"scroll_speed": "Scroll speed",
	&"edge_scrolling": "Scroll at the screen edge", &"fullscreen": "Full screen",
}

var _value_labels := {}
var _key_buttons := {}
var _hint: Label
# The action that waits for its new key; empty for none.
var _waiting := &""


func _init() -> void:
	name = "Settings"
	process_mode = PROCESS_MODE_ALWAYS
	set_anchors_preset(PRESET_FULL_RECT)
	var shade := ColorRect.new()
	shade.color = Color(0, 0, 0, 0.65)
	shade.set_anchors_preset(PRESET_FULL_RECT)
	add_child(shade)
	var center := CenterContainer.new()
	center.set_anchors_preset(PRESET_FULL_RECT)
	add_child(center)
	var panel := PanelContainer.new()
	panel.theme_type_variation = &"CrestPanel"
	center.add_child(panel)
	var content := VBoxContainer.new()
	content.add_theme_constant_override("separation", 14)
	panel.add_child(content)
	content.add_child(_label("Settings", &"BannerLabel", HORIZONTAL_ALIGNMENT_CENTER))
	var columns := HBoxContainer.new()
	columns.add_theme_constant_override("separation", 48)
	content.add_child(columns)
	var general := _column(columns, "Game")
	for setting: StringName in TITLES:
		general.add_child(_choice_row(setting))
	var keys := _column(columns, "Keys")
	for action: StringName in Settings.KEY_ACTIONS:
		keys.add_child(_key_row(action))
	_hint = _label("", &"MutedLabel", HORIZONTAL_ALIGNMENT_CENTER)
	content.add_child(_hint)
	var buttons := HBoxContainer.new()
	buttons.alignment = BoxContainer.ALIGNMENT_CENTER
	buttons.add_theme_constant_override("separation", 20)
	content.add_child(buttons)
	buttons.add_child(_button("Restore defaults", 260, func() -> void:
		_waiting = &""
		Settings.reset()))
	buttons.add_child(_button("Done", 260, close))


func _ready() -> void:
	Settings.changed.connect(_refresh)
	_refresh()


func close() -> void:
	closed.emit()
	queue_free()


# Before the interface and the match: a key that is being chosen must not do what it does now.
func _input(event: InputEvent) -> void:
	if not event is InputEventKey or not event.pressed or event.echo:
		return
	var key: Key = event.physical_keycode
	if _waiting.is_empty():
		if event.is_action_pressed("pause_match"):
			get_viewport().set_input_as_handled()
			close()
		return
	get_viewport().set_input_as_handled()
	if key == KEY_ESCAPE:
		_waiting = &""
		_refresh()
	elif Settings.bind(_waiting, key):
		_waiting = &""
		_refresh()
	else:
		_hint.text = "%s has a fixed meaning. Press another key, or Esc to keep the old one." % Settings.key_name(key)


func _refresh() -> void:
	for setting: StringName in _value_labels:
		var value: Variant = Settings.value(setting)
		_value_labels[setting].text = ("On" if value else "Off") if value is bool else "%d %%" % value
	for action: StringName in _key_buttons:
		_key_buttons[action].text = "Press a key" if action == _waiting else Settings.key_name(Settings.key_of(action))
	_hint.text = "Click a key to change it. A key that is already used changes places." if _waiting.is_empty() else "Esc keeps the old key."


func _choice_row(setting: StringName) -> Control:
	var row := _row(TITLES[setting])
	row.add_child(_button("<", ROW_HEIGHT, Settings.step.bind(setting, -1)))
	var value := _label("", &"NumberLabel", HORIZONTAL_ALIGNMENT_CENTER)
	value.custom_minimum_size.x = 84
	row.add_child(value)
	row.add_child(_button(">", ROW_HEIGHT, Settings.step.bind(setting, 1)))
	_value_labels[setting] = value
	return row


func _key_row(action: StringName) -> Control:
	var row := _row(Settings.KEY_ACTIONS[action])
	var button := _button("", 180, func() -> void:
		_waiting = action
		_refresh())
	_key_buttons[action] = button
	row.add_child(button)
	return row


func _column(parent: Control, title: String) -> VBoxContainer:
	var column := VBoxContainer.new()
	column.custom_minimum_size.x = 440
	column.add_theme_constant_override("separation", 6)
	column.add_child(_label(title, &"TitleLabel", HORIZONTAL_ALIGNMENT_LEFT))
	parent.add_child(column)
	return column


func _row(title: String) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.custom_minimum_size.y = ROW_HEIGHT
	var label := _label(title, &"Label", HORIZONTAL_ALIGNMENT_LEFT)
	label.size_flags_horizontal = SIZE_EXPAND_FILL
	row.add_child(label)
	return row


func _label(text: String, variation: StringName, alignment: HorizontalAlignment) -> Label:
	var label := Label.new()
	label.text = text
	label.theme_type_variation = variation
	label.horizontal_alignment = alignment
	label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	return label


func _button(text: String, width: float, action: Callable) -> Button:
	var button := Button.new()
	button.text = text
	button.custom_minimum_size = Vector2(width, ROW_HEIGHT)
	# Otherwise Space and Enter press it while a key is chosen.
	button.focus_mode = FOCUS_NONE
	button.pressed.connect(action)
	return button
