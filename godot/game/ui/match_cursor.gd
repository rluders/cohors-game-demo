class_name MatchCursor
extends Node
## Changes the mouse cursor to what a click would do (UI-CUR-01).

const PATH := "res://assets/ui/cursors/cursor_%s.svg"
## The point of each picture that clicks.
const HOTSPOTS := {&"default": Vector2(2, 2), &"attack": Vector2(24, 24), &"gather": Vector2(2, 2), &"work": Vector2(2, 2)}
const REFRESH_SECONDS := 0.08

## The next left click is the target of an order or an ability.
var is_targeting := false

var _world: MatchWorld
var _selection: SelectionManager
var _shown := &""
var _refresh_left := 0.0


static func use(id: StringName) -> void:
	# Not preloaded: the session uses this before the first import of a fresh clone.
	if ResourceLoader.exists(PATH % id):
		Input.set_custom_mouse_cursor(load(PATH % id), Input.CURSOR_ARROW, HOTSPOTS[id])


func setup(world: MatchWorld, selection: SelectionManager) -> void:
	_world = world
	_selection = selection


func _exit_tree() -> void:
	use(&"default")


func _process(delta: float) -> void:
	_refresh_left -= delta
	if _refresh_left > 0.0:
		return
	_refresh_left = REFRESH_SECONDS
	var wanted := _wanted()
	if wanted != _shown:
		_shown = wanted
		use(wanted)


func _wanted() -> StringName:
	if get_viewport().gui_get_hovered_control() != null:
		return &"default"
	if is_targeting:
		return &"attack"
	var units: Array[GameUnit] = []
	for id in _selection.get_selected_ids():
		var unit := _world.registry.resolve(id) as GameUnit
		if unit != null:
			units.append(unit)
	if units.is_empty():
		return &"default"
	var mask := GameIds.LAYER_UNITS | GameIds.LAYER_BUILDINGS | GameIds.LAYER_RESOURCES
	var hit: Dictionary = Picking.for_viewport(get_viewport()).pick(get_viewport().get_mouse_position(), mask)
	if hit.is_empty():
		return &"default"
	var target := (hit["collider"] as Node).get_parent()
	var has_worker := units.any(func(unit: GameUnit) -> bool: return unit.data.is_worker())
	if target is ResourceNode:
		return &"gather" if has_worker else &"default"
	if target is GameBuilding or target is GameUnit:
		# The cursor must not betray what the fog hides.
		if target.team != GameIds.PLAYER:
			return &"attack" if _world.is_visible_to(GameIds.PLAYER, target) else &"default"
		if has_worker and target is GameBuilding and (not target.is_completed or target.health.current_health < target.health.max_health):
			return &"work"
	return &"default"
