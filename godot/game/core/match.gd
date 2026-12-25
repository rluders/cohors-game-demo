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
var _markers := OrderMarkers.new()
# What the next left click does while the cursor is targeting; called with the mouse position.
var _aim: Callable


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
	selection.picking_profile.select_mask = GameIds.LAYER_UNITS | GameIds.LAYER_BUILDINGS
	commands.picking_profile.command_mask = GameIds.LAYER_TERRAIN | GameIds.LAYER_UNITS | GameIds.LAYER_BUILDINGS | GameIds.LAYER_RESOURCES
	var validator := OrderValidator.new()
	validator.world = world
	commands.validator = validator
	commands.map_bounds = map.bounds()
	placement.setup(world)
	hud.setup(world, selection, placement)
	hud.minimap_ordered.connect(_order_move)
	hud.order_pressed.connect(_on_order_pressed)
	hud.ability_pressed.connect(_on_ability_pressed)
	_cursor.setup(world, selection)
	_markers.name = "OrderMarkers"
	add_child(_markers)
	_markers.setup(world, selection, commands.order_events)
	var effects := BattleEffects.new()
	effects.name = "BattleEffects"
	add_child(effects)
	effects.setup(world)
	var sounds := MatchSounds.new()
	sounds.name = "MatchSounds"
	add_child(sounds)
	sounds.setup(world)
	var ambience := Ambience.new()
	ambience.name = "Ambience"
	add_child(ambience)
	ambience.setup(camera_rig.camera)
	add_child(_cursor)


func _process(_delta: float) -> void:
	# While a building is being placed, clicks belong to the placement.
	selection.set_process_unhandled_input(not placement.is_active())


# _input, so that the click of an attack-move or an ability neither selects nor gives another order.
func _input(event: InputEvent) -> void:
	if not _cursor.is_targeting:
		return
	if event.is_action_pressed("select") and get_viewport().gui_get_hovered_control() == null:
		get_viewport().set_input_as_handled()
		_stop_aiming()
		_aim.call((event as InputEventMouse).position)
	elif event.is_action_pressed("command") or event.is_action_pressed("pause_match"):
		get_viewport().set_input_as_handled()
		_stop_aiming()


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
			_start_aiming(func(at: Vector2) -> void: commands.issue_at(at, commands.input_policy(), Command.ATTACK_MOVE), 0.0)
		Command.HOLD:
			commands.issue_hold(commands.input_policy())
		Command.STOP:
			commands.enqueue(Command.create(Command.STOP, GameIds.PLAYER, selection.get_selected_ids()))


func _on_ability_pressed(units: Array[GameUnit], ability: AbilityData) -> void:
	_start_aiming(func(at: Vector2) -> void:
		var picking := Picking.for_viewport(get_viewport())
		var hit: Dictionary = picking.pick(at, GameIds.LAYER_UNITS)
		var ground: Variant = picking.screen_to_world(at)
		var target := (hit["collider"] as Node).get_parent() as GameUnit if not hit.is_empty() and ability.target != AbilityData.Target.POINT else null
		var alive := units.filter(func(unit: Variant) -> bool: return is_instance_valid(unit) and unit.is_alive())
		hud.report(world.abilities.use(alive, target, Vector2(ground.x, ground.z) if ground != null else Vector2.INF)), ability.radius)


func _start_aiming(action: Callable, radius: float) -> void:
	_aim = action
	_cursor.is_targeting = true
	_markers.aim_radius = radius


func _stop_aiming() -> void:
	_cursor.is_targeting = false
	_markers.aim_radius = 0.0


func _order_move(point: Vector2) -> void:
	var ids := selection.get_selected_ids()
	if not ids.is_empty():
		commands.enqueue_batch(commands.build_formation_commands(ids, commands.formation, Vector3(point.x, 0, point.y)))
