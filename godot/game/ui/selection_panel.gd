class_name SelectionPanel
extends PanelContainer
## Shows what is selected: one entity with its portrait, health and values, or a group as tiles, and the
## production queue of a building.

signal tile_pressed(entity: BaseEntity)
signal queue_pressed(building: GameBuilding, index: int)

const WIDTH := 1000.0
const HEIGHT := 196.0
const TILE_SIZE := 72.0
const MAX_TILES := 20
const KIND_ICONS := {
	UnitData.Kind.WORKER: &"worker", UnitData.Kind.SOLDIER: &"soldier",
	UnitData.Kind.VEHICLE: &"vehicle", UnitData.Kind.CREATURE: &"soldier",
}
# Ships and aircraft are recognised by where they move.
const DOMAIN_ICONS := {GameIds.WATER: &"ship", GameIds.AIR: &"aircraft"}

var _world: MatchWorld
var _single: HBoxContainer
var _portrait: SlotButton
var _title: Label
var _health: ProgressBar
var _health_text: Label
var _values: HBoxContainer
var _state: Label
var _group: GridContainer
var _more: Label
var _queue_box: VBoxContainer
var _queue_title: Label
var _progress: ProgressBar
var _queue: Array[SlotButton] = []
var _entities: Array[BaseEntity] = []
var _shown_values := ""


func setup(world: MatchWorld) -> void:
	_world = world
	custom_minimum_size = Vector2(WIDTH, HEIGHT)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 18)
	add_child(row)
	_build_single(row)
	_group = GridContainer.new()
	_group.columns = MAX_TILES / 2
	_group.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_group.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	for i in MAX_TILES:
		var tile := SlotButton.create(TILE_SIZE)
		tile.pressed.connect(func() -> void: tile_pressed.emit(_entities[i]))
		tile.visible = false
		_group.add_child(tile)
	row.add_child(_group)
	_more = _add_label(row, &"NumberLabel")
	_build_queue(row)


## The picture of a unit or building: its portrait, or a plain icon of its kind.
static func picture_of(data: Resource) -> Texture2D:
	if data is AbilityData or data is TeamUpgradeData:
		return UiTheme.icon(data.id)
	var found := VisualRegistry.portrait(data.asset_id)
	if found != null:
		return found
	if data is BuildingData:
		return UiTheme.icon(&"building")
	return UiTheme.icon(DOMAIN_ICONS.get(data.domain, KIND_ICONS[data.kind]))


func show_entities(selected: Array[BaseEntity]) -> void:
	_entities = selected
	visible = not selected.is_empty()
	if selected.is_empty():
		return
	var is_single := selected.size() == 1
	_single.visible = is_single
	_group.visible = not is_single
	_more.visible = selected.size() > MAX_TILES
	if is_single:
		_show_single(selected[0])
	else:
		_show_group(selected)
	var building := selected[0] as GameBuilding if is_single else null
	_show_queue(building if building != null and building.is_completed and building.production != null else null)


func _show_single(entity: BaseEntity) -> void:
	_title.text = entity.data.display_name
	_portrait.set_picture(picture_of(entity.data), 6.0)
	var health: DamageableComponent = entity.health
	var ratio := float(health.current_health) / health.max_health
	_health.value = ratio
	_health.add_theme_stylebox_override("fill", UiTheme.bar_fill(SlotButton.health_color(ratio)))
	_health_text.text = "%d / %d" % [health.current_health, health.max_health]
	_state.text = _state_of(entity)
	_show_values(entity)


func _show_values(entity: BaseEntity) -> void:
	var data: Resource = entity.data
	var shown := "%s %d %d" % [data.asset_id, entity.team, _world.upgrades.count(entity.team)]
	if _shown_values == shown:
		return
	_shown_values = shown
	for child in _values.get_children():
		_values.remove_child(child)
		child.queue_free()
	if data is UnitData:
		var weapon: AttackComponent = entity.weapon
		_add_value(&"damage", str(weapon.damage), "%s: %d %s damage" % [data.weapon_name, weapon.damage, data.damage_type])
		_add_value(&"range", "%s m" % _number(weapon.attack_range), "Weapon range")
		var speed: float = data.speed * _world.upgrades.factor(entity.team, UpgradeService.SPEED, data.id)
		_add_value(&"speed", "%s m/s" % _number(speed), "Speed")
	_add_value(&"armor", String(data.armor_class), "Armour class")
	_add_value(&"sight", "%d m" % data.sight, "Sight")


func _add_value(icon: StringName, text: String, hint: String) -> void:
	var box := HBoxContainer.new()
	box.tooltip_text = hint
	box.add_child(small_icon(icon, 22.0))
	_add_label(box, &"Label").text = text
	_values.add_child(box)


static func _number(value: float) -> String:
	return String.num(value, 1).trim_suffix(".0")


static func small_icon(id: StringName, side: float) -> TextureRect:
	var image := TextureRect.new()
	image.texture = UiTheme.icon(id)
	image.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	image.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	image.custom_minimum_size = Vector2(side, side)
	image.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return image


func _state_of(entity: BaseEntity) -> String:
	if entity is GameBuilding:
		if not entity.is_completed:
			return "Under construction: %d%%" % (entity.progress * 100)
		if entity.production != null and entity.production.is_population_blocked():
			return "Supply blocked"
		if entity.production != null and _world.production.is_exit_blocked(entity):
			return "Exit blocked"
		return ""
	if entity.data.is_worker():
		if _world.harvest.is_waiting_for_storage(entity):
			return "Waiting: storage full"
		var load := _world.harvest.carried(entity)
		return "Carrying %d %s" % [load, String(_world.harvest.carried_type(entity)).capitalize()] if load > 0 else "Worker"
	var effect := _world.abilities.effect_on(entity)
	if effect != null:
		return effect.display_name
	return entity.data.weapon_name + (", in cover" if entity.brain.is_in_cover() else "")


func _show_group(selected: Array[BaseEntity]) -> void:
	for i in MAX_TILES:
		var tile: SlotButton = _group.get_child(i)
		tile.visible = i < selected.size()
		if tile.visible:
			var entity := selected[i]
			tile.disabled = false
			tile.set_picture(picture_of(entity.data), 4.0)
			tile.tooltip_text = entity.data.display_name
			tile.set_bar(float(entity.health.current_health) / entity.health.max_health, true)
	_more.text = "+%d" % (selected.size() - MAX_TILES)


func _show_queue(building: GameBuilding) -> void:
	_queue_box.visible = building != null
	if building == null:
		return
	var queue := _world.production.queue_of(building)
	_queue_title.text = "Production" if queue.is_empty() else queue[0].display_name
	_progress.value = 0.0 if queue.is_empty() else building.production.get_progress()
	for i in _queue.size():
		if i < queue.size():
			_queue[i].disabled = false
			_queue[i].set_picture(picture_of(queue[i]), 4.0)
			_queue[i].tooltip_text = "Cancel %s" % queue[i].display_name
		else:
			_queue[i].clear()


func _build_single(row: HBoxContainer) -> void:
	_single = HBoxContainer.new()
	_single.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_single.add_theme_constant_override("separation", 18)
	row.add_child(_single)
	_portrait = SlotButton.create(156)
	_portrait.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_portrait.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	_single.add_child(_portrait)
	var column := VBoxContainer.new()
	column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	column.alignment = BoxContainer.ALIGNMENT_CENTER
	column.add_theme_constant_override("separation", 8)
	_single.add_child(column)
	_title = _add_label(column, &"TitleLabel")
	_health = _add_bar(column, 22)
	_health_text = _add_label(_health, &"Label")
	_health_text.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_health_text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_health_text.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_values = HBoxContainer.new()
	_values.add_theme_constant_override("separation", 14)
	column.add_child(_values)
	_state = _add_label(column, &"MutedLabel")


func _build_queue(row: HBoxContainer) -> void:
	_queue_box = VBoxContainer.new()
	_queue_box.alignment = BoxContainer.ALIGNMENT_CENTER
	_queue_box.add_theme_constant_override("separation", 8)
	row.add_child(_queue_box)
	_queue_title = _add_label(_queue_box, &"Label")
	var slots := HBoxContainer.new()
	_queue_box.add_child(slots)
	for i in _world.catalog.rules.production_queue_size:
		var slot := SlotButton.create(TILE_SIZE - 8.0)
		slot.pressed.connect(func() -> void: queue_pressed.emit(_entities[0] as GameBuilding, i))
		slots.add_child(slot)
		_queue.append(slot)
	_progress = _add_bar(_queue_box, 16)


func _add_bar(parent: Node, height: float) -> ProgressBar:
	var bar := ProgressBar.new()
	bar.custom_minimum_size.y = height
	bar.show_percentage = false
	bar.max_value = 1.0
	bar.step = 0.0
	parent.add_child(bar)
	return bar


func _add_label(parent: Node, variation: StringName) -> Label:
	var label := Label.new()
	label.theme_type_variation = variation
	label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(label)
	return label
