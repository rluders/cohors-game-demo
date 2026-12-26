class_name EntityParts
## Builds the Cohors components shared by units and buildings. They must exist, with their owner set, before
## the entity enters the tree.

const RING := preload("res://addons/cohors/features/selection/selection_ring.tscn")
const RING_THICKNESS := 0.14

static var _ring_materials := {}


static func component_root(entity: Node3D) -> Node:
	var root := Node.new()
	root.name = "Components"
	entity.add_child(root)
	return root


static func add_component(root: Node, component: BaseComponent, component_name: String) -> void:
	component.name = component_name
	root.add_child(component)
	component.owner = root.get_parent()


static func add_selectable(entity: Node3D, root: Node, radius: float) -> SelectableComponent:
	var ring: Sprite3D = RING.instantiate()
	# The sprite is a one-metre quad and the ring shader takes its radius in metres.
	ring.scale = Vector3.ONE * (radius + RING_THICKNESS) * 2.0
	ring.material_override = _ring_material(ring.material_override, radius)
	ring.position.y = 0.08
	entity.add_child(ring)
	var selectable := SelectableComponent.new()
	selectable.root_entity = entity
	selectable.selection_sprite = ring
	selectable.highlight_color = Color("7ee787")
	add_component(root, selectable, "Selectable")
	return selectable


static func _ring_material(template: ShaderMaterial, radius: float) -> ShaderMaterial:
	if not _ring_materials.has(radius):
		var material: ShaderMaterial = template.duplicate()
		material.set_shader_parameter("radius", radius)
		material.set_shader_parameter("thickness", RING_THICKNESS)
		_ring_materials[radius] = material
	return _ring_materials[radius]


static func add_health(root: Node, maximum: int, armor: StringName, repairable: bool, world: MatchWorld) -> DamageableComponent:
	var health := DamageableComponent.new()
	health.max_health = maximum
	health.armor_class = armor
	health.is_repairable = repairable
	health.damage_types = world.catalog.damage_matrix
	health.event_channel = world.combat_events
	add_component(root, health, "Health")
	return health


## Lets a soldier go down instead of dying (GDD: Downed soldiers). MatchWorld advances it.
static func add_downed(root: Node, health: DamageableComponent, rules: RulesData) -> DownedComponent:
	var downed := DownedComponent.new()
	downed.damageable = health
	downed.auto_step = false
	downed.bleed_out_ticks = roundi(rules.downed_seconds * GameIds.TICKS_PER_SECOND)
	downed.rescue_ticks = roundi(rules.rescue_seconds * GameIds.TICKS_PER_SECOND)
	downed.rescue_health_share = rules.rescue_health_percent / 100.0
	downed.rescue_range = rules.rescue_range
	downed.finish_damage = -1
	downed.counts_while_downed = false
	add_component(root, downed, "Downed")
	return downed


## Raises maximum and current health by the same amount. A DamageableComponent can only be set up again, at full
## health, so the damage taken so far is put back (Cohors issue in the capability map).
static func raise_max_health(health: DamageableComponent, maximum: int) -> void:
	var taken := health.max_health - health.current_health
	health.max_health = maximum
	health._model.configure(maximum, health.is_repairable)
	health._configure_types()
	health._model.apply_damage(taken)


## The body that mouse picking hits. Gameplay never collides with it.
static func add_pick_body(entity: Node3D, shape: Shape3D, height: float, layer: int) -> void:
	var body := StaticBody3D.new()
	body.name = "PickBody"
	body.collision_layer = layer
	body.collision_mask = 0
	var collision := CollisionShape3D.new()
	collision.shape = shape
	collision.position.y = height / 2
	body.add_child(collision)
	entity.add_child(body)
