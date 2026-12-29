extends Node
## Autoload `Settings`: what the player chose on the settings screen, kept in a file and applied at once.

signal changed

const FILE := "user://settings.cfg"
## Name -> the values on offer. The opponent is chosen in the main menu, the rest on the settings screen.
const CHOICES := {
	&"volume": [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
	&"interface_volume": [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
	&"opponent": [AiLevel.EASY, AiLevel.NORMAL, AiLevel.HARD],
	&"interface_scale": [80, 90, 100, 110, 120],
	&"scroll_speed": [50, 75, 100, 150, 200],
	&"edge_scrolling": [false, true],
	&"fullscreen": [false, true],
}
const DEFAULTS := {&"opponent": AiLevel.NORMAL, &"volume": 80, &"interface_volume": 80, &"interface_scale": 100, &"scroll_speed": 100, &"edge_scrolling": true, &"fullscreen": false}
## The actions whose key can be changed, in the order of the screen.
const KEY_ACTIONS := {
	&"attack_move": "Attack-move", &"stop_units": "Stop", &"hold_position": "Hold position", &"next_formation": "Next formation", &"form_squad": "Form or dissolve a squad", &"retreat": "Retreat", &"queue_order": "Queue orders",
	&"focus_headquarters": "Go to headquarters", &"card_1": "Command 1", &"card_2": "Command 2", &"card_3": "Command 3",
	&"card_4": "Command 4", &"card_5": "Command 5", &"card_6": "Command 6",
}
## Keys with a fixed meaning.
const RESERVED: Array[Key] = [KEY_ESCAPE, KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_CTRL, KEY_META, KEY_ENTER, KEY_SPACE, KEY_TAB, KEY_F3,
	KEY_0, KEY_1, KEY_2, KEY_3, KEY_4, KEY_5, KEY_6, KEY_7, KEY_8, KEY_9]

## Another file in tests, so that they never touch the player's.
var file := FILE

var _values := DEFAULTS.duplicate()
var _default_keys := {}


func _ready() -> void:
	for action: StringName in KEY_ACTIONS:
		_default_keys[action] = key_of(action)
	# The tests run with the defaults, whatever the person at this computer prefers.
	if DisplayServer.get_name() != "headless":
		load_file()


func value(setting: StringName) -> Variant:
	return _values[setting]


## Takes the next or previous of the offered values; stops at the ends.
func step(setting: StringName, direction: int) -> void:
	var choices: Array = CHOICES[setting]
	_values[setting] = choices[clampi(choices.find(_values[setting]) + direction, 0, choices.size() - 1)]
	_commit()


func key_of(action: StringName) -> Key:
	for event in InputMap.action_get_events(action):
		if event is InputEventKey:
			return event.physical_keycode
	return KEY_NONE


## What is printed on the key: the keys are bound by position, and layouts differ.
func key_name(key: Key) -> String:
	var label := DisplayServer.keyboard_get_label_from_physical(key) if DisplayServer.get_name() != "headless" else key
	return OS.get_keycode_string(label if label != KEY_NONE else key)


## Gives `action` the key. An action that had it gets the old key of `action` in return, so no action is left without
## one. False for a key with a fixed meaning.
func bind(action: StringName, key: Key) -> bool:
	if key == KEY_NONE or key in RESERVED:
		return false
	for other: StringName in KEY_ACTIONS:
		if other != action and key_of(other) == key:
			_set_key(other, key_of(action))
	_set_key(action, key)
	_commit()
	return true


func reset() -> void:
	_values = DEFAULTS.duplicate()
	for action: StringName in _default_keys:
		_set_key(action, _default_keys[action])
	_commit()


## Values the game does not know, from another version or an edited file, are ignored.
func load_file() -> void:
	var config := ConfigFile.new()
	if config.load(file) == OK:
		for setting: StringName in CHOICES:
			var stored: Variant = config.get_value("game", setting, DEFAULTS[setting])
			_values[setting] = stored if stored in CHOICES[setting] else DEFAULTS[setting]
		var used := {}
		for action: StringName in KEY_ACTIONS:
			var stored: Variant = config.get_value("keys", action, _default_keys[action])
			used[stored if stored is int and not stored in RESERVED else 0] = action
		if used.size() == KEY_ACTIONS.size() and not used.has(0):
			for key: int in used:
				_set_key(used[key], key as Key)
	_apply()


func _commit() -> void:
	var config := ConfigFile.new()
	for setting: StringName in _values:
		config.set_value("game", setting, _values[setting])
	for action: StringName in KEY_ACTIONS:
		config.set_value("keys", action, int(key_of(action)))
	var error := config.save(file)
	if error != OK:
		push_warning("Settings: cannot write %s: %s" % [file, error_string(error)])
	_apply()


func _apply() -> void:
	get_tree().root.content_scale_factor = _values[&"interface_scale"] / 100.0
	# A tool that runs the game with --script chooses its own window.
	if DisplayServer.get_name() != "headless" and get_tree().get_script() == null:
		var mode := DisplayServer.WINDOW_MODE_FULLSCREEN if _values[&"fullscreen"] else DisplayServer.WINDOW_MODE_WINDOWED
		var is_full := DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN
		if is_full != _values[&"fullscreen"]:
			DisplayServer.window_set_mode(mode)
	changed.emit()


func _set_key(action: StringName, key: Key) -> void:
	InputMap.action_erase_events(action)
	var event := InputEventKey.new()
	event.physical_keycode = key
	InputMap.action_add_event(action, event)
