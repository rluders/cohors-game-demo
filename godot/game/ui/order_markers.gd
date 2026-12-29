class_name OrderMarkers
extends Node3D
## Confirms the player's orders on the ground (GDD: Feedback): a ring where a unit will go, a red cross where it
## will fight, and the rally point of the selected building. It listens to the Cohors order channel, so orders
## from the mouse, the keys and the minimap are all shown.

const SECONDS := 0.7
const HEIGHT := 0.12
const REFRESH_SECONDS := 0.08
const MOVE_COLOR := Color("e8dcc2")
const ATTACK_COLOR := Color("ff5a45")
const RALLY_COLOR := Color("35d6ee")

static var _meshes := {}

var _world: MatchWorld
var _selection: SelectionManager
var _rally := MeshInstance3D.new()
var _line := MeshInstance3D.new()
var _area := MeshInstance3D.new()

## Shows a circle of this size at the mouse, for an ability that hits an area; 0 for none.
var aim_radius := 0.0
## Asked where the selected soldiers would go while the mouse is on a low wall.
var commands: GroupCommands

var _places: Array[MeshInstance3D] = []
var _refresh_left := 0.0


func setup(world: MatchWorld, selection: SelectionManager, orders: EventChannel) -> void:
	_world = world
	_selection = selection
	orders.subscribe(_on_order)
	tree_exiting.connect(orders.unsubscribe.bind(_on_order))
	_rally.mesh = _ring(RALLY_COLOR)
	var strip := BoxMesh.new()
	strip.size = Vector3(0.12, 0.02, 1.0)
	strip.material = _material(Color(RALLY_COLOR, 0.55))
	_line.mesh = strip
	var circle := TorusMesh.new()
	circle.inner_radius = 0.95
	circle.outer_radius = 1.0
	circle.rings = 48
	circle.ring_segments = 4
	circle.material = _material(ATTACK_COLOR)
	_area.mesh = circle
	for part: MeshInstance3D in [_rally, _line, _area]:
		part.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		part.visible = false
		add_child(part)


func _process(delta: float) -> void:
	_show_area()
	_refresh_left -= delta
	if _refresh_left <= 0.0:
		_refresh_left = REFRESH_SECONDS
		_show_places()
	var building := _rallying_building()
	_rally.visible = building != null
	_line.visible = building != null
	if building == null:
		return
	var rally := building.production.get_rally()
	var target: Node3D = _world.registry.resolve(rally["target"]) if rally["kind"] == ProductionComponent.RALLY_ENTITY else null
	var at := Vector2(target.global_position.x, target.global_position.z) if target != null else Vector2(rally["position"])
	var from := NavigationService.edge_point(building.footprint(), at)
	_rally.position = Vector3(at.x, HEIGHT, at.y)
	var span := at - from
	_line.position = Vector3(from.x + span.x / 2, HEIGHT, from.y + span.y / 2)
	_line.rotation.y = atan2(span.x, span.y)
	_line.scale.z = maxf(span.length(), 0.01)


func _show_area() -> void:
	var at: Variant = Picking.for_viewport(get_viewport()).screen_to_world(get_viewport().get_mouse_position()) if aim_radius > 0.0 else null
	_area.visible = at != null
	if at != null:
		_area.position = Vector3(at.x, HEIGHT, at.z)
		_area.scale = Vector3(aim_radius, 1.0, aim_radius)


# The places in cover that an order to the wall under the mouse would give.
func _show_places() -> void:
	var places: Array = []
	if commands != null and get_viewport().gui_get_hovered_control() == null:
		var at: Variant = Picking.for_viewport(get_viewport()).screen_to_world(get_viewport().get_mouse_position())
		if at != null and _world.cover.wall_at(Vector2(at.x, at.z)).has_area():
			var group: Array[GameUnit] = []
			for id in _selection.get_selected_ids():
				var unit := _world.registry.resolve(id) as GameUnit
				if unit != null and unit.is_alive() and unit.team == GameIds.PLAYER and unit.data.takes_cover():
					group.append(unit)
			places = commands.places_of(group, Vector2(at.x, at.z)).values()
	while _places.size() < places.size():
		var marker := MeshInstance3D.new()
		marker.mesh = _ring(RALLY_COLOR)
		marker.scale = Vector3.ONE * 0.6
		marker.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(marker)
		_places.append(marker)
	for i in _places.size():
		_places[i].visible = i < places.size()
		if i < places.size():
			_places[i].position = Vector3(places[i].x, HEIGHT, places[i].y)


func _rallying_building() -> GameBuilding:
	var ids := _selection.get_selected_ids()
	var building := _world.registry.resolve(ids[0]) as GameBuilding if ids.size() == 1 else null
	return building if building != null and building.production != null and building.production.has_rally() else null


func _on_order(event: GameEvent) -> void:
	if event.name != GameEvents.ORDER_ISSUED:
		return
	var type := StringName(event.payload["command"])
	var target := _world.registry.resolve(event.other) as Node3D if EntityId.is_valid(event.other) else null
	if target != null:
		var is_hostile: bool = target.team == GameIds.ENEMY
		_flash(target.global_position, is_hostile, 2.2)
	elif event.target is Vector3:
		_flash(event.target, type in [Command.ATTACK_MOVE, Command.ABILITY], 1.0)


func _flash(at: Vector3, is_attack: bool, size: float) -> void:
	var mark := MeshInstance3D.new()
	mark.mesh = _cross(ATTACK_COLOR) if is_attack else _ring(MOVE_COLOR)
	mark.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mark.position = Vector3(at.x, HEIGHT, at.z)
	mark.scale = Vector3.ONE * size
	add_child(mark)
	var tween := mark.create_tween()
	tween.tween_property(mark, "scale", Vector3.ONE * size * 0.35, SECONDS).set_ease(Tween.EASE_IN).set_trans(Tween.TRANS_QUAD)
	tween.tween_callback(mark.queue_free)


static func _ring(color: Color) -> Mesh:
	if not _meshes.has(color):
		var ring := TorusMesh.new()
		ring.inner_radius = 0.62
		ring.outer_radius = 0.8
		ring.rings = 24
		ring.ring_segments = 4
		ring.material = _material(color)
		_meshes[color] = ring
	return _meshes[color]


static func _cross(color: Color) -> Mesh:
	if not _meshes.has(color):
		var tool := SurfaceTool.new()
		var bar := BoxMesh.new()
		bar.size = Vector3(1.7, 0.05, 0.24)
		for angle: float in [PI / 4, -PI / 4]:
			tool.append_from(bar, 0, Transform3D(Basis(Vector3.UP, angle), Vector3.ZERO))
		tool.set_material(_material(color))
		_meshes[color] = tool.commit()
	return _meshes[color]


static func _material(color: Color) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.albedo_color = color
	return material
