class_name GameBuilding
extends BuildingEntity
## A structure of the game: a Cohors BuildingEntity configured from BuildingData. It starts as a construction
## site or completed; the services in MatchWorld decide what a completed building does.

signal destroyed(building: GameBuilding)

const SITE_SIGHT := 4

@export var data: BuildingData

var is_completed := false
## Construction progress, 0..1.
var progress := 0.0
var health: DamageableComponent
var production: ProductionComponent
## PlacementWorld token of the footprint.
var reservation := 0

var _visual: Node3D


## Call before adding the building to the tree.
func setup(owner_team: int, center: Vector2, world: MatchWorld) -> void:
	team = owner_team
	building_type = data.id
	# Attacks are measured to the edge of the footprint.
	target_size = data.footprint
	position = Vector3(center.x, 0, center.y)
	sight_range = SITE_SIGHT
	var root := EntityParts.component_root(self)
	health = EntityParts.add_health(root, data.max_health, data.armor_class, true, world)
	health.on_destroyed.connect(func() -> void: destroyed.emit(self))
	var selectable := EntityParts.add_selectable(self, root, maxf(data.footprint.x, data.footprint.y) * 0.72)
	HealthBar.attach(self, health, selectable, 7.0, 5.0)
	if not data.produces.is_empty() or not world.catalog.upgrades_at(data.id).is_empty():
		production = ProductionComponent.new()
		production.max_queue_size = world.catalog.rules.production_queue_size
		production.footprint_size = Vector2(data.footprint)
		production.exit_search_rings = world.catalog.rules.production_exit_rings
		EntityParts.add_component(root, production, "Production")
	var shape := BoxShape3D.new()
	shape.size = Vector3(data.footprint.x, 4, data.footprint.y)
	EntityParts.add_pick_body(self, shape, 4, GameIds.LAYER_BUILDINGS)
	_visual = VisualRegistry.building(data)
	add_child(_visual)
	BuildingFire.attach(self)


func ground() -> Vector2:
	return Vector2(global_position.x, global_position.z)


func footprint() -> Rect2:
	return Rect2(ground() - Vector2(data.footprint) / 2, data.footprint)


func is_alive() -> bool:
	return health.is_alive()


func set_progress(value: float) -> void:
	progress = value
	# Presentation: the structure rises out of its pad.
	_visual.scale.y = lerpf(0.15, 1.0, value)


func complete() -> void:
	is_completed = true
	sight_range = data.sight
	set_progress(1.0)


func _on_command_issued(command: String, target: Variant, context: Dictionary) -> void:
	# A building that only researches has nobody to send to a rally point.
	if is_completed and not data.produces.is_empty():
		super(command, target, context)
