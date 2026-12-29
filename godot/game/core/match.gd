extends Node
## The match scene: starts the world with the session's choices and connects the player to it.

@onready var world: MatchWorld = %World
@onready var camera_rig: IsoCameraRig = %CameraRig
@onready var selection: SelectionManager = %SelectionManager
@onready var commands: GroupCommands = %CommandManager
@onready var fog: FogOfWarManager = %FogOfWar
@onready var placement: PlacementController = %Placement
@onready var hud: Hud = %Hud

## Who retreats gathers this far from the headquarters, on the side of the enemy, in metres.
const RETREAT_BEFORE := 9.0

var _cursor := MatchCursor.new()
var _markers := OrderMarkers.new()
var _casts := AbilityOrders.new()


func _ready() -> void:
	var map: BattlefieldMap = load(GameSession.map_path)
	var ai_teams: Array[int] = []
	if GameSession.ai_enabled:
		ai_teams.append(GameIds.ENEMY)
	world.start(map, GameSession.factions(), ai_teams, {GameIds.ENEMY: AiLevel.of(Settings.value(&"opponent"))})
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
	commands.cover = world.cover
	_casts.setup(world, hud.report)
	commands.abilities = _casts
	commands.cancel_targeting_action = &"pause_match"
	commands.targeting_changed.connect(_on_targeting_changed)
	commands.order_events.subscribe(_on_order_event)
	placement.setup(world)
	hud.setup(world, selection, placement)
	hud.minimap_ordered.connect(_order_move)
	hud.order_pressed.connect(_on_order_pressed)
	commands.shape_changed.connect(hud.show_formation)
	hud.ability_pressed.connect(_on_ability_pressed)
	selection.selection_changed.connect(_on_selection_changed)
	_cursor.setup(world, selection)
	_markers.name = "OrderMarkers"
	add_child(_markers)
	_markers.setup(world, selection, commands.order_events)
	_markers.commands = commands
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
	var console := MatchConsole.new()
	console.name = "MatchConsole"
	add_child(console)
	console.setup(world, selection, camera_rig)


func _process(_delta: float) -> void:
	# While a building is being placed, clicks belong to the placement.
	selection.set_process_unhandled_input(not placement.is_active())


func _exit_tree() -> void:
	commands.order_events.unsubscribe(_on_order_event)


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("stop_units"):
		_on_order_pressed(Command.STOP)
	elif event.is_action_pressed("retreat"):
		_retreat()
	elif event.is_action_pressed("form_squad"):
		_toggle_squad()
	elif event.is_action_pressed("next_formation"):
		commands.next_shape()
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
		Hud.RETREAT:
			_retreat()
		Hud.SQUAD:
			_toggle_squad()
		Hud.FORMATION:
			commands.next_shape()
		Command.ATTACK_MOVE:
			commands.begin_targeting(Command.ATTACK_MOVE)
		Command.HOLD:
			commands.issue_hold(commands.input_policy())
		Command.STOP:
			commands.enqueue(Command.create(Command.STOP, GameIds.PLAYER, selection.get_selected_ids()))


# Whoever selects a member selects the squad; with Alt held, only what was clicked.
func _on_selection_changed(ids: Array[int]) -> void:
	if not Input.is_key_pressed(KEY_ALT):
		selection.select_ids(world.squads.complete(ids))


# Without a group speed: everybody runs.
func _retreat() -> void:
	var headquarters := world.headquarters_of(GameIds.PLAYER)
	var ids := selection.get_selected_ids()
	if headquarters == null or ids.is_empty():
		return
	var home := headquarters.footprint().get_center()
	var front := (world.map.bounds().get_center() - home).normalized() * RETREAT_BEFORE
	var orders := commands.build_formation_commands(ids, commands.formation, Vector3(home.x + front.x, 0, home.y + front.y))
	for order in orders:
		order.payload.erase(GroupCommands.PACE)
	commands.enqueue_batch(orders)


# Makes a squad of the selection, or dissolves it when it is exactly one squad.
func _toggle_squad() -> void:
	var units: Array[GameUnit] = []
	for id in selection.get_selected_ids():
		var unit := world.registry.resolve(id) as GameUnit
		if unit != null:
			units.append(unit)
	if units.is_empty():
		return
	var squad := world.squads.of(units[0])
	if squad != SquadService.NONE and units.all(func(unit: GameUnit) -> bool: return world.squads.of(unit) == squad):
		world.squads.dissolve(squad)
	else:
		hud.report(world.squads.form(units))


func _on_ability_pressed(units: Array[GameUnit], ability: AbilityData) -> void:
	_casts.units = units
	var kind := Command.ABILITY_TARGET_POINT if ability.target == AbilityData.Target.POINT else Command.ABILITY_TARGET_ENTITY
	if commands.begin_targeting(Command.ABILITY, {"slot": AbilityOrders.SLOT, "target_kind": kind}):
		_markers.aim_radius = ability.radius


func _on_targeting_changed(type: StringName) -> void:
	_cursor.is_targeting = not type.is_empty()
	_markers.aim_radius = 0.0


# An ability aimed at nothing never reaches AbilityOrders.
func _on_order_event(event: GameEvent) -> void:
	if event.name == GameEvents.ORDER_FAILED and event.payload.get("command") == Command.ABILITY:
		_casts.use(null, Vector2.INF)


func _order_move(point: Vector2) -> void:
	var ids := selection.get_selected_ids()
	if not ids.is_empty():
		commands.enqueue_batch(commands.build_formation_commands(ids, commands.formation, Vector3(point.x, 0, point.y)))
