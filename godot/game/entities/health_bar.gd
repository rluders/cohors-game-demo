class_name HealthBar
extends MeshInstance3D
## A bar above an entity, shown while it is damaged or selected.

const SHADER := preload("res://game/entities/health_bar.gdshader")
const HEALTHY := Color("66e673")
const HURT := Color("f2b84b")
const CRITICAL := Color("f0533f")

static var _material: ShaderMaterial

var _health: DamageableComponent
var _selectable: SelectableComponent


static func attach(entity: Node3D, health: DamageableComponent, selectable: SelectableComponent, height: float, width: float) -> void:
	if _material == null:
		_material = ShaderMaterial.new()
		_material.shader = SHADER
		_material.render_priority = 3
	var bar := HealthBar.new()
	bar._health = health
	bar._selectable = selectable
	var quad := QuadMesh.new()
	quad.size = Vector2(width, 0.22)
	bar.mesh = quad
	bar.material_override = _material
	bar.position.y = height
	entity.add_child(bar)


func _process(_delta: float) -> void:
	var ratio := float(_health.current_health) / _health.max_health
	visible = ratio > 0.0 and (ratio < 1.0 or _selectable.is_selected)
	if visible:
		set_instance_shader_parameter("ratio", ratio)
		set_instance_shader_parameter("fill", HEALTHY if ratio > 0.6 else (HURT if ratio > 0.3 else CRITICAL))
