class_name GroupBar
extends GridContainer
## The saved control groups (GDD: Commands): a picture of the most common unit, how many there are and their health.
## A click recalls the group, a double click also moves the camera to it, like the keys.

const COLUMNS := 4
const SLOT := 66.0
## In the order of the keys on the keyboard.
const DIGITS: Array[int] = [1, 2, 3, 4, 5, 6, 7, 8, 9, 0]

var _selection: SelectionManager
var _world: MatchWorld
var _slots := {}


func setup(world: MatchWorld, selection: SelectionManager) -> void:
	_world = world
	_selection = selection
	columns = COLUMNS
	mouse_filter = MOUSE_FILTER_IGNORE
	add_theme_constant_override("h_separation", 4)
	add_theme_constant_override("v_separation", 4)
	for digit in DIGITS:
		var slot := SlotButton.create(SLOT)
		slot.visible = false
		slot.pressed.connect(selection.recall_control_group.bind(digit))
		add_child(slot)
		_slots[digit] = slot


func refresh() -> void:
	for digit in DIGITS:
		var members: Array[BaseEntity] = []
		for id in _selection.get_control_group(digit):
			var entity := _world.registry.resolve(id) as BaseEntity
			if entity != null:
				members.append(entity)
		var slot: SlotButton = _slots[digit]
		slot.visible = not members.is_empty()
		if slot.visible:
			_fill(slot, digit, members)


func _fill(slot: SlotButton, digit: int, members: Array[BaseEntity]) -> void:
	var counts := {}
	var health := 0.0
	for entity in members:
		counts[entity.data] = counts.get(entity.data, 0) + 1
		health += float(entity.health.current_health) / entity.data.max_health
	var commonest: Resource = members[0].data
	for data: Resource in counts:
		if counts[data] > counts[commonest]:
			commonest = data
	slot.set_problem("", false)
	slot.set_picture(SelectionPanel.picture_of(commonest), 12.0)
	slot.set_key(KEY_0 + digit as Key, false)
	slot.set_count(members.size())
	slot.set_bar(clampf(health / members.size(), 0.0, 1.0), true)
	slot.tooltip_text = "Group %d: %s" % [digit, ", ".join(counts.keys().map(func(data: Resource) -> String:
		return "%d %s" % [counts[data], data.display_name]))]
