class_name Hud
extends Control
## The match interface (GDD: Interface). It reads the world and calls its services; it holds no game state.

## A right click on the minimap, in map coordinates.
signal minimap_ordered(point: Vector2)
## An order button of the command card: a Command type.
signal order_pressed(type: StringName)
## The button of an ability that needs a target, for these units.
signal ability_pressed(units: Array[GameUnit], ability: AbilityData)

## The order button that changes the formation.
const FORMATION := &"formation"
## The order button that forms or dissolves a squad. It stands above the orders.
const SQUAD := &"squad"
const RETREAT := &"retreat"
const REFRESH_SECONDS := 0.15
const ALERT_SECONDS := 5.0
const ATTACK_ALERT_SECONDS := 10.0
const EDGE := 14.0
const MINIMAP_SIZE := 250.0
const AIM_NAMES := {
	AbilityData.Target.SELF: "Itself", AbilityData.Target.UNIT: "An enemy unit",
	AbilityData.Target.VEHICLE: "An enemy vehicle", AbilityData.Target.POINT: "Enemies",
}
const VALUE_NAMES := {
	UpgradeService.HEALTH: "health", UpgradeService.SPEED: "speed", UpgradeService.DAMAGE: "damage",
	UpgradeService.STRUCTURE_DAMAGE: "damage against buildings", UpgradeService.RANGE: "weapon range",
	UpgradeService.ABILITY_COST: "Aether cost of abilities",
}

var _world: MatchWorld
var _selection: SelectionManager
var _placement: PlacementController
var _shape := GroupFormation.Shape.LINE

var _amounts := {}
var _time: Label
var _rift: Label
var _alert_panel: PanelContainer
var _alert: Label
var _alert_icon: TextureRect
var _selection_panel: SelectionPanel
var _card: CommandCard
var _overlay: Control
var _overlay_title: Label
var _overlay_text: Label
var _overlay_buttons: VBoxContainer
var _groups := GroupBar.new()
var _alert_left := 0.0
var _attack_alert_left := 0.0
var _refresh_left := 0.0
var _storage_warned := false


func setup(world: MatchWorld, selection: SelectionManager, placement: PlacementController) -> void:
	_world = world
	_selection = selection
	# In the next frame, so that a key pressed right after selecting finds its command.
	selection.selection_changed.connect(func(_ids: Array[int]) -> void: _refresh_left = 0.0)
	_placement = placement
	theme = UiTheme.of(world.factions[GameIds.PLAYER])
	texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	_build()
	placement.refused.connect(report)
	world.abilities.refused.connect(func(unit: GameUnit, reason: String) -> void:
		if unit.team == GameIds.PLAYER:
			report(reason))
	world.entity_attacked.connect(_on_attacked)
	world.building_completed.connect(func(building: GameBuilding) -> void:
		if building.team == GameIds.PLAYER:
			show_alert("%s completed" % building.data.display_name, false))
	world.upgrades.researched.connect(func(team: int, upgrade: TeamUpgradeData) -> void:
		if team == GameIds.PLAYER:
			show_alert("%s researched" % upgrade.display_name, false))
	world.rift_site.captured.connect(func(team: int) -> void:
		show_alert("Rift Site captured" if team == GameIds.PLAYER else "The enemy holds the Rift Site", team != GameIds.PLAYER))
	world.rift_site.lost.connect(func(team: int) -> void:
		if team == GameIds.PLAYER:
			show_alert("Rift Site lost"))
	world.match_ended.connect(_on_match_ended)


func _process(delta: float) -> void:
	if _world == null:
		return
	_attack_alert_left -= delta
	_alert_left -= delta
	_alert_panel.visible = _alert_left > 0.0
	_refresh_left -= delta
	if _refresh_left <= 0.0:
		_refresh_left = REFRESH_SECONDS
		_refresh()


## News is shown plainly; a warning is amber and carries the alert sign.
func show_alert(text: String, is_warning := true, sound := &"") -> void:
	Sound.play(sound if not sound.is_empty() else (&"ui_alert" if is_warning else &"ui_news"))
	_alert.text = text
	_alert.modulate = UiPalette.WARNING if is_warning else Color.WHITE
	_alert_icon.visible = is_warning
	_alert_left = ALERT_SECONDS


func toggle_pause() -> void:
	if _world.is_over:
		return
	if get_tree().paused:
		_close_overlay()
	else:
		get_tree().paused = true
		_show_overlay("Paused", "", {
			"Resume": _close_overlay,
			"Settings": func() -> void: add_child(SettingsPanel.new()),
			"Surrender": func() -> void:
				_close_overlay()
				_world.surrender(GameIds.PLAYER),
			"Main menu": GameSession.return_to_menu,
		})


# The world is paused, so only the interface hears the key that resumes it.
func _unhandled_input(event: InputEvent) -> void:
	if get_tree().paused and event.is_action_pressed("pause_match"):
		get_viewport().set_input_as_handled()
		toggle_pause()


func _refresh() -> void:
	var ledger := _world.ledger
	var team := GameIds.PLAYER
	var is_storage_full := false
	for type in GameIds.RESOURCES:
		var is_full := ledger.room(team, type) <= 0
		is_storage_full = is_storage_full or is_full
		_show_amount(type, ledger.amount(team, type), ledger.capacity(team), is_full)
	_show_amount(&"supply", ledger.supply_used(team), ledger.supply_capacity(team), ledger.supply_used(team) >= ledger.supply_capacity(team))
	_time.text = _clock()
	if is_storage_full and not _storage_warned:
		show_alert("Storage full")
	_storage_warned = is_storage_full
	_show_rift()
	_groups.refresh()
	_refresh_selection()


func _clock() -> String:
	return "%02d:%02d" % [_world.elapsed_seconds() / 60, _world.elapsed_seconds() % 60]


func _show_amount(type: StringName, amount: int, capacity: int, is_full: bool) -> void:
	var labels: Array = _amounts[type]
	labels[0].text = str(amount)
	labels[1].text = "/ %d" % capacity
	labels[0].modulate = UiPalette.WARNING if is_full else Color.WHITE


func _show_rift() -> void:
	var site := _world.rift_site
	var text := "Neutral"
	var shown := site.holder()
	if site.is_contested():
		text = "Contested"
	elif site.holder() == GameIds.PLAYER:
		text = "Yours"
	elif site.holder() == GameIds.ENEMY:
		text = "Enemy"
	elif site.capture_progress() > 0.0:
		text = "Being captured %d%%" % (site.capture_progress() * 100)
		shown = site.capturing_team()
	_rift.text = text
	_rift.modulate = Color.WHITE if shown == GameIds.NEUTRAL else _world.team_color(shown).lightened(0.35)


func _refresh_selection() -> void:
	var selected: Array[BaseEntity] = []
	for id in _selection.get_selected_ids():
		var entity := _world.registry.resolve(id) as BaseEntity
		if entity != null:
			selected.append(entity)
	_selection_panel.show_entities(selected)
	var actions: Array[Dictionary] = []
	if not selected.is_empty():
		if selected[0] is GameBuilding:
			actions = _building_actions(selected[0])
		else:
			actions = _unit_actions(selected)
	_card.show_actions(actions)


# --- Command card -------------------------------------------------------------------------------------------

func _unit_actions(selected: Array[BaseEntity]) -> Array[Dictionary]:
	var actions: Array[Dictionary] = []
	if selected.any(func(entity: BaseEntity) -> bool: return entity is GameUnit and entity.data.is_worker()):
		for data in _world.catalog.buildings_of(_world.factions[GameIds.PLAYER]):
			if data.is_headquarters():
				continue
			var action := _paid_action(data, data.cost(), actions.size(), _begin_placement.bind(data))
			if not _world.has_completed(GameIds.PLAYER, data.requires):
				action["problem"] = "Requires %s" % _world.catalog.building(data.requires).display_name
				action["is_locked"] = true
			actions.append(action)
	for group in _casters(selected):
		var ability := _world.abilities.of(group[0])
		var action := _paid_action(ability, _world.abilities.cost_of(group[0]), actions.size(), func() -> void:
			var ready: Array[GameUnit] = group.filter(func(unit: Variant) -> bool: return is_instance_valid(unit) and unit.is_alive())
			if ability.target == AbilityData.Target.SELF or not _world.abilities.problem(ready).is_empty():
				report(_world.abilities.use(ready))
			else:
				ability_pressed.emit(ready, ability))
		action["inset"] = 16.0
		action["title"] += "\n" + _describe(ability)
		action["problem"] = _world.abilities.problem(group)
		action["sweep"] = _world.abilities.cooldown_of(group) / ability.cooldown
		actions.append(action)
	actions.append(_order_action(Command.ATTACK_MOVE, &"attack_move", 0, Settings.key_of(&"attack_move"), "Attack-move: then click the destination"))
	actions.append(_order_action(Command.STOP, &"stop", 1, Settings.key_of(&"stop_units"), "Stop"))
	actions.append(_order_action(Command.HOLD, &"hold", 2, Settings.key_of(&"hold_position"), "Hold position"))
	if actions.all(func(action: Dictionary) -> bool: return action["slot"] != CommandCard.FIRST_ORDER_SLOT - 2):
		actions.append(_order_action(RETREAT, &"retreat", -2, Settings.key_of(&"retreat"), "Retreat to the headquarters"))
	if selected.size() > 1:
		actions.append(_order_action(FORMATION, GroupFormation.ICONS[_shape], 3, Settings.key_of(&"next_formation"),
				"Formation: %s\nThe shape in which a group arrives" % GroupFormation.NAMES[_shape]))
		var soldiers := selected.filter(func(entity: BaseEntity) -> bool: return entity is GameUnit and not entity.data.is_worker())
		if soldiers.size() > 1 and actions.all(func(action: Dictionary) -> bool: return action["slot"] != CommandCard.FIRST_ORDER_SLOT - 1):
			actions.append(_order_action(SQUAD, &"squad", -1, Settings.key_of(&"form_squad"), "Form a squad, or dissolve it"))
	return actions


# The selected units that have an ability, one group for each unit type.
func _casters(selected: Array[BaseEntity]) -> Array[Array]:
	var groups := {}
	for entity in selected:
		if entity is GameUnit and entity.is_alive() and _world.abilities.of(entity) != null:
			if not groups.has(entity.data):
				groups[entity.data] = [] as Array[GameUnit]
			groups[entity.data].append(entity)
	var found: Array[Array] = []
	found.assign(groups.values())
	return found


func _describe(ability: AbilityData) -> String:
	var parts := PackedStringArray()
	if ability.unit_damage > 0:
		parts.append("%d %s damage" % [ability.unit_damage, ability.unit_damage_type])
	if ability.building_damage > 0:
		parts.append("%d %s damage to buildings" % [ability.building_damage, ability.building_damage_type])
	if not ability.effect.is_empty():
		parts.append(_describe_effect(_world.catalog.effect(ability.effect), ability.effect_seconds))
	if ability.reveal_seconds > 0.0:
		parts.append("revealed for %d s" % ability.reveal_seconds)
	if not ability.aftermath.is_empty():
		parts.append("then " + _describe_effect(_world.catalog.effect(ability.aftermath), ability.aftermath_seconds))
	var aim: String = AIM_NAMES[ability.target]
	if ability.radius > 0.0:
		aim += " within %s m" % String.num(ability.radius)
	return "%s\n%s" % [aim, ", ".join(parts)]


func _describe_effect(effect: EffectData, seconds: float) -> String:
	var parts := PackedStringArray()
	if effect.speed == 0.0:
		parts.append("cannot move")
	elif effect.speed != 1.0:
		parts.append("%+d%% speed" % roundi((effect.speed - 1.0) * 100))
	if effect.attack_cooldown != 1.0:
		parts.append("%+d%% attack speed" % roundi((1.0 / effect.attack_cooldown - 1.0) * 100))
	if effect.damage_taken != 1.0:
		parts.append("%+d%% %s damage taken" % [roundi((effect.damage_taken - 1.0) * 100), effect.damage_taken_type])
	return "%s for %s s" % [" and ".join(parts), String.num(seconds, 1).trim_suffix(".0")]


func _building_actions(building: GameBuilding) -> Array[Dictionary]:
	var actions: Array[Dictionary] = []
	if not building.is_completed:
		actions.append({"id": &"cancel", "slot": CommandCard.CANCEL_SLOT, "picture": UiTheme.icon(&"cancel"), "inset": 18.0,
			"title": "Cancel construction", "run": func() -> void:
				if is_instance_valid(building):
					_world.construction.cancel(building)})
	elif building.production != null:
		for id in building.data.produces:
			var data := _world.catalog.unit(id)
			actions.append(_paid_action(data, data.cost(), actions.size(), func() -> void:
				if is_instance_valid(building):
					report(_world.production.enqueue(building, data))))
		for upgrade in _world.catalog.upgrades_at(building.data.id):
			var action := _paid_action(upgrade, upgrade.cost(), actions.size(), func() -> void:
				if is_instance_valid(building):
					report(_world.production.research(building, upgrade)))
			action["inset"] = 16.0
			action["title"] += "\n" + _describe_upgrade(upgrade)
			var problem := _world.upgrades.problem(GameIds.PLAYER, upgrade)
			if not problem.is_empty():
				action["problem"] = problem
				action["cost"] = {}
			actions.append(action)
	return actions


func _describe_upgrade(upgrade: TeamUpgradeData) -> String:
	var parts := PackedStringArray()
	for change in upgrade.changes:
		var unit := _world.catalog.unit(change["unit"])
		parts.append("%s: %+d%% %s" % [unit.display_name if unit != null else "All units", roundi((change["factor"] - 1.0) * 100),
			VALUE_NAMES[change["value"]]])
	return "\n".join(parts)


func _paid_action(data: Resource, cost: Dictionary, slot: int, run: Callable) -> Dictionary:
	var missing := _world.ledger.missing(GameIds.PLAYER, cost)
	var parts := PackedStringArray()
	for type: StringName in cost:
		if cost[type] > 0:
			parts.append("%d %s" % [cost[type], String(type).capitalize()])
	return {"id": data.id, "slot": slot, "key": Settings.key_of(&"card_%d" % (slot + 1)) if slot < CommandCard.KEY_SLOTS else KEY_NONE, "picture": SelectionPanel.picture_of(data),
		"title": "%s\n%s" % [data.display_name, ", ".join(parts)], "cost": cost, "missing": missing, "run": run,
		"problem": "" if missing.is_empty() else "Not enough %s" % String(missing).capitalize()}


# The keys of the orders are input actions, read by the match and by Cohors, so they are only shown here.
func _order_action(type: StringName, icon: StringName, index: int, key: Key, title: String) -> Dictionary:
	return {"id": icon, "slot": CommandCard.FIRST_ORDER_SLOT + index, "key": key, "is_shortcut": false, "inset": 20.0,
		"picture": UiTheme.icon(icon), "title": title, "run": func() -> void: order_pressed.emit(type)}


# The builders are read at the click: the selection may have changed since the card was filled.
func _begin_placement(data: BuildingData) -> void:
	var workers: Array[GameUnit] = []
	for id in _selection.get_selected_ids():
		var unit := _world.registry.resolve(id) as GameUnit
		if unit != null and unit.data.is_worker():
			workers.append(unit)
	_placement.begin(data, workers)


## Shows why an action was refused; nothing when it was not.
func show_formation(shape: GroupFormation.Shape) -> void:
	_shape = shape


func report(problem: String) -> void:
	if not problem.is_empty():
		show_alert(problem, true, &"ui_refused")


# --- Alerts and result --------------------------------------------------------------------------------------

func _on_attacked(entity: BaseEntity) -> void:
	if entity.team == GameIds.PLAYER and _attack_alert_left <= 0.0:
		_attack_alert_left = ATTACK_ALERT_SECONDS
		show_alert("Your base is under attack" if entity is GameBuilding else "Your units are under attack")


func _on_match_ended(winner: int) -> void:
	var title := "Draw" if winner == GameIds.NEUTRAL else ("Victory" if winner == GameIds.PLAYER else "Defeat")
	_show_overlay(title, "Match time %s" % _clock(), {
		"Play again": GameSession.start_match.bind(GameSession.player_faction),
		"Main menu": GameSession.return_to_menu,
	})


func _show_overlay(title: String, text: String, buttons: Dictionary) -> void:
	_overlay_title.text = title
	_overlay_text.text = text
	_overlay_text.visible = not text.is_empty()
	for child in _overlay_buttons.get_children():
		_overlay_buttons.remove_child(child)
		child.queue_free()
	for caption: String in buttons:
		var button := Button.new()
		button.text = caption
		button.custom_minimum_size = Vector2(360, 56)
		button.pressed.connect(buttons[caption])
		_overlay_buttons.add_child(button)
	_overlay.visible = true


func _close_overlay() -> void:
	get_tree().paused = false
	_overlay.visible = false


# --- Layout -------------------------------------------------------------------------------------------------

func _build() -> void:
	_build_top()
	_build_minimap()
	_selection_panel = SelectionPanel.new()
	_selection_panel.theme_type_variation = &"CrestPanel"
	_selection_panel.setup(_world)
	_place(_selection_panel, PRESET_CENTER_BOTTOM)
	_selection_panel.tile_pressed.connect(func(entity: BaseEntity) -> void:
		if is_instance_valid(entity):
			_selection.select_ids([entity.entity_id] as Array[int]))
	_selection_panel.queue_pressed.connect(func(building: GameBuilding, index: int) -> void:
		if is_instance_valid(building):
			_world.production.cancel(building, index))
	_groups.setup(_world, _selection)
	_place(_groups, PRESET_BOTTOM_LEFT)
	_groups.grow_horizontal = GROW_DIRECTION_END
	_groups.offset_top -= MINIMAP_SIZE + 3 * EDGE
	_groups.offset_bottom -= MINIMAP_SIZE + 3 * EDGE
	_card = CommandCard.new()
	_place(_card, PRESET_BOTTOM_RIGHT)
	_build_overlay()


func _build_top() -> void:
	var middle := HBoxContainer.new()
	middle.add_theme_constant_override("separation", 10)
	_place(middle, PRESET_CENTER_TOP)
	_time = _counter(middle, &"time")
	_time.custom_minimum_size.x = 62
	_rift = _counter(middle, &"rift")
	_rift.get_parent().get_parent().tooltip_text = "Rift Site"
	var right := HBoxContainer.new()
	right.add_theme_constant_override("separation", 8)
	_place(right, PRESET_TOP_RIGHT)
	for type: StringName in GameIds.RESOURCES + [&"supply"]:
		var amount := _counter(right, type)
		amount.custom_minimum_size.x = 44
		amount.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		var capacity := _label(amount.get_parent(), &"MutedLabel")
		_amounts[type] = [amount, capacity]
		amount.get_parent().get_parent().tooltip_text = String(type).capitalize()
	var menu := SlotButton.create(46)
	menu.disabled = false
	menu.set_picture(UiTheme.icon(&"menu"), 11.0)
	menu.tooltip_text = "Menu [Esc]"
	menu.pressed.connect(toggle_pause)
	right.add_child(menu)
	_alert_panel = PanelContainer.new()
	_alert_panel.theme_type_variation = &"SlimPanel"
	_alert_panel.mouse_filter = MOUSE_FILTER_IGNORE
	_place(_alert_panel, PRESET_CENTER_TOP)
	_alert_panel.offset_top = 78
	var row := HBoxContainer.new()
	row.mouse_filter = MOUSE_FILTER_IGNORE
	_alert_panel.add_child(row)
	_alert_icon = SelectionPanel.small_icon(&"alert", 26)
	row.add_child(_alert_icon)
	_alert = _label(row, &"NumberLabel")


func _build_minimap() -> void:
	var minimap: Minimap = $Minimap
	var frame := PanelContainer.new()
	frame.mouse_filter = MOUSE_FILTER_STOP
	add_child(frame)
	move_child(frame, 0)
	var side := MINIMAP_SIZE + 2 * EDGE
	frame.set_anchors_and_offsets_preset(PRESET_BOTTOM_LEFT)
	frame.offset_left = EDGE
	frame.offset_right = EDGE + side
	frame.offset_top = -EDGE - side
	frame.offset_bottom = -EDGE
	minimap.offset_left = 2 * EDGE
	minimap.offset_right = 2 * EDGE + MINIMAP_SIZE
	minimap.offset_top = -2 * EDGE - MINIMAP_SIZE
	minimap.offset_bottom = -2 * EDGE
	var colors: Array[Color] = []
	for team in GameIds.TEAMS:
		colors.append(_world.team_color(team))
	minimap.team_colors = colors
	minimap.marker_size = 4.5
	minimap.minimap_clicked.connect(func(point: Vector2, button: int) -> void:
		if button == MOUSE_BUTTON_RIGHT:
			minimap_ordered.emit(point))
	minimap.background_texture = _world.map_view.overview


func _build_overlay() -> void:
	_overlay = ColorRect.new()
	(_overlay as ColorRect).color = Color(0.01, 0.02, 0.04, 0.6)
	_overlay.visible = false
	add_child(_overlay)
	_overlay.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	var center := CenterContainer.new()
	_overlay.add_child(center)
	center.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	var panel := PanelContainer.new()
	panel.theme_type_variation = &"CrestPanel"
	panel.custom_minimum_size.x = 480
	center.add_child(panel)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 12)
	panel.add_child(column)
	_overlay_title = _label(column, &"BannerLabel")
	_overlay_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_overlay_text = _label(column, &"NumberLabel")
	_overlay_text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_overlay_buttons = VBoxContainer.new()
	_overlay_buttons.size_flags_horizontal = SIZE_SHRINK_CENTER
	_overlay_buttons.add_theme_constant_override("separation", 10)
	column.add_child(_overlay_buttons)


# A small frame with an icon and a value; returns the label of the value.
func _counter(parent: Node, icon: StringName) -> Label:
	var panel := PanelContainer.new()
	panel.theme_type_variation = &"SlimPanel"
	parent.add_child(panel)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 8)
	row.mouse_filter = MOUSE_FILTER_IGNORE
	panel.add_child(row)
	row.add_child(SelectionPanel.small_icon(icon, 28))
	return _label(row, &"NumberLabel")


func _place(control: Control, preset: LayoutPreset) -> void:
	add_child(control)
	control.set_anchors_and_offsets_preset(preset, Control.PRESET_MODE_MINSIZE, int(EDGE))
	var is_right := preset in [PRESET_TOP_RIGHT, PRESET_BOTTOM_RIGHT]
	var is_top := preset in [PRESET_TOP_RIGHT, PRESET_CENTER_TOP]
	control.grow_horizontal = GROW_DIRECTION_BEGIN if is_right else GROW_DIRECTION_BOTH
	control.grow_vertical = GROW_DIRECTION_END if is_top else GROW_DIRECTION_BEGIN


func _label(parent: Node, variation: StringName) -> Label:
	var label := Label.new()
	label.theme_type_variation = variation
	label.mouse_filter = MOUSE_FILTER_IGNORE
	parent.add_child(label)
	return label
