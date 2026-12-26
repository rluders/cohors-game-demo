class_name HealthBar
extends MeshInstance3D
## A bar above an entity, shown while it is damaged or selected.

const SHADER := preload("res://game/entities/health_bar.gdshader")
const HEALTHY := Color("66e673")
const HURT := Color("f2b84b")
const CRITICAL := Color("f0533f")
const HELPED := Color("f4f7fa")

# Above a body that lies on the ground.
const DOWN_HEIGHT := 1.0

static var _material: ShaderMaterial

var _health: DamageableComponent
# Null for what cannot go down.
var _downed: DownedComponent
var _height := 0.0
var _selectable: SelectableComponent


static func attach(entity: Node3D, health: DamageableComponent, selectable: SelectableComponent, height: float, width: float,
		downed: DownedComponent = null) -> void:
	if _material == null:
		_material = ShaderMaterial.new()
		_material.shader = SHADER
		_material.render_priority = 3
	var bar := HealthBar.new()
	bar._health = health
	bar._downed = downed
	bar._selectable = selectable
	var quad := QuadMesh.new()
	quad.size = Vector2(width, 0.22)
	bar.mesh = quad
	bar.material_override = _material
	bar.position.y = height
	bar._height = height
	entity.add_child(bar)


func _process(_delta: float) -> void:
	if _downed != null and _downed.is_downed():
		# The time that is left, or the help that has been given.
		var is_helped := not _downed.get_rescuers().is_empty()
		visible = true
		position.y = DOWN_HEIGHT
		set_instance_shader_parameter("ratio", _downed.get_rescue_progress() if is_helped else float(_downed.get_ticks_left()) / _downed.bleed_out_ticks)
		set_instance_shader_parameter("fill", HELPED if is_helped else CRITICAL)
		return
	position.y = _height
	var ratio := float(_health.current_health) / _health.max_health
	visible = ratio > 0.0 and (ratio < 1.0 or _selectable.is_selected)
	if visible:
		set_instance_shader_parameter("ratio", ratio)
		set_instance_shader_parameter("fill", HEALTHY if ratio > 0.6 else (HURT if ratio > 0.3 else CRITICAL))
