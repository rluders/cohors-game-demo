class_name CommandCard
extends PanelContainer
## The 4 x 3 grid of commands (GDD: Interface). The first two rows hold what the selection can build or produce,
## the last row the orders. Slots never move: only what they show changes.

const COLUMNS := 4
const SLOTS := 12
const SLOT_SIZE := 86.0
## The slots from the first on that have a key: the input actions card_1 to card_6.
const KEY_SLOTS := 6
const FIRST_ORDER_SLOT := 8
const CANCEL_SLOT := 11

var _slots: Array[SlotButton] = []
var _runs: Array[Callable] = []
# What the card shows. Slots are filled again only when it changes, so a click is never lost.
var _shown := ""


func _init() -> void:
	var grid := GridContainer.new()
	grid.columns = COLUMNS
	add_child(grid)
	for i in SLOTS:
		var slot := SlotButton.create(SLOT_SIZE)
		slot.pressed.connect(func() -> void: _runs[i].call())
		grid.add_child(slot)
		_slots.append(slot)
		_runs.append(Callable())


func _ready() -> void:
	# Keys are written on the slots when these are filled.
	Settings.changed.connect(func() -> void: _shown = "")


## Fills the card. Each action is {id, slot, picture, run} and optionally `key`, `is_shortcut`, `cost`, `inset`,
## `title`, `problem`, `is_locked`, `missing` and `sweep`.
func show_actions(actions: Array[Dictionary]) -> void:
	var content := ",".join(actions.map(func(a: Dictionary) -> String: return "%s@%d" % [a["id"], a["slot"]]))
	if content != _shown:
		_shown = content
		for slot in _slots:
			slot.clear()
		for action in actions:
			var slot := _slots[action["slot"]]
			slot.set_picture(action["picture"], action.get("inset", 5.0))
			if action.has("key"):
				slot.set_key(action["key"], action.get("is_shortcut", true))
			slot.set_problem("", false)
			slot.set_cost(action.get("cost", {}))
	for action in actions:
		var slot := _slots[action["slot"]]
		_runs[action["slot"]] = action["run"]
		slot.set_sweep(action.get("sweep", 0.0))
		var problem: String = action.get("problem", "")
		var text: String = action["title"] + ("\n" + problem if not problem.is_empty() else "")
		if slot.tooltip_text != text:
			slot.tooltip_text = text
			slot.set_problem(problem, action.get("is_locked", false), action.get("sweep", 0.0) > 0.0)
			slot.set_cost(action.get("cost", {}), action.get("missing", &""))


func slot(index: int) -> SlotButton:
	return _slots[index]
