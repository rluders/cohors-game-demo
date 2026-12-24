extends Node
## The match scene: starts the world with the session's choices and connects the player to it.

@onready var world: MatchWorld = %World
@onready var camera_rig: IsoCameraRig = %CameraRig
@onready var selection: SelectionManager = %SelectionManager
@onready var commands: CommandManager = %CommandManager
@onready var fog: FogOfWarManager = %FogOfWar
@onready var placement: PlacementController = %Placement
@onready var hud: Hud = %Hud

var _cursor := MatchCursor.new()
# The mouse press that placed a building or gave an order, until it is released.
var _used_click := false


func _ready() -> void:
	var map: MapDefinition = load(GameSession.map_path)
	var ai_teams: Array[int] = []
	if GameSession.ai_enabled:
		ai_teams.append(GameIds.ENEMY)
	world.start(map, GameSession.factions(), ai_teams)
	fog.vision_manager = world.vision
	fog.visible = true
	camera_rig.map_bounds = map.bounds()
	# center_on() animates; the opening view should simply be there.
	var home := map.starts[GameIds.PLAYER]
	camera_rig.position = camera_rig.centering_position(Vector3(home.x, 0, home.y))
	selection.camera = camera_rig
	selection.set_process(false)
	selection.picking_profile.select_mask = GameIds.LAYER_UNITS | GameIds.LAYER_BUILDINGS
	commands.picking_profile.command_mask = GameIds.LAYER_TERRAIN | GameIds.LAYER_UNITS | GameIds.LAYER_BUILDINGS | GameIds.LAYER_RESOURCES
	var validator := OrderValidator.new()
	validator.world = world
	commands.validator = validator
	commands.map_bounds = map.bounds()
	placement.setup(world)
	placement.finished.connect(func() -> void: _used_click = true)
	hud.setup(world, selection, placement)
	hud.minimap_ordered.connect(_order_move)
	hud.order_pressed.connect(_on_order_pressed)
	_cursor.setup(world, selection)
	var markers := OrderMarkers.new()
	markers.name = "OrderMarkers"
	add_child(markers)
	markers.setup(world, selection, commands.order_events)
	var effects := BattleEffects.new()
	effects.name = "BattleEffects"
	add_child(effects)
	effects.setup(world)
	var ambience := Ambience.new()
	ambience.name = "Ambience"
	add_child(ambience)
	ambience.setup(camera_rig.camera)
	add_child(_cursor)


func _process(delta: float) -> void:
	# SelectionManager polls the mouse button and would also take clicks on the HUD and on the building ghost,
	# or the release of such a click. It only runs for a press that began on the world, until its release.
	if _used_click:
		_used_click = Input.is_action_pressed("select")
		return
	var busy := placement.is_active() or get_viewport().gui_get_hovered_control() != null
	if selection.is_dragging or (not busy and Input.is_action_just_pressed("select")):
		selection._process(delta)


# _input, so that the click of an attack-move neither selects nor gives another order.
func _input(event: InputEvent) -> void:
	if not _cursor.is_targeting:
		return
	if event.is_action_pressed("select") and get_viewport().gui_get_hovered_control() == null:
		get_viewport().set_input_as_handled()
		_cursor.is_targeting = false
		_used_click = true
		commands.issue_at((event as InputEventMouse).position, commands.input_policy(), Command.ATTACK_MOVE)
	elif event.is_action_pressed("command") or event.is_action_pressed("pause_match"):
		get_viewport().set_input_as_handled()
		_cursor.is_targeting = false


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("stop_units"):
		_on_order_pressed(Command.STOP)
	elif event.is_action_pressed("focus_headquarters"):
		var headquarters := world.headquarters_of(GameIds.PLAYER)
		if headquarters != null:
			camera_rig.center_on(headquarters.global_position)
	elif event.is_action_pressed("pause_match"):
		hud.toggle_pause()


func _on_order_pressed(type: StringName) -> void:
	if selection.get_selected_ids().is_empty():
		return
	match type:
		Command.ATTACK_MOVE:
			_cursor.is_targeting = true
		Command.HOLD:
			commands.issue_hold(commands.input_policy())
		Command.STOP:
			commands.enqueue(Command.create(Command.STOP, GameIds.PLAYER, selection.get_selected_ids()))


func _order_move(point: Vector2) -> void:
	var ids := selection.get_selected_ids()
	if not ids.is_empty():
		commands.enqueue_batch(commands.build_formation_commands(ids, commands.formation, Vector3(point.x, 0, point.y)))
