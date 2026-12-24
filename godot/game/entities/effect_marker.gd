class_name EffectMarker
extends Node3D
## Shows the status effect of a unit: its icon above the health bar and a shape at the feet. A boost is a star,
## a weakness a broken ring, so the two differ without colour.

const BOOST := Color("ffd36a")
const WEAKNESS := Color("9db4d6")
const POINTS := 8
const ICON_SIZE := 1.5

static var _shapes := {}

var _icon := Sprite3D.new()
var _shape := MeshInstance3D.new()


static func attach(entity: Node3D, height: float, radius: float) -> EffectMarker:
	var marker := EffectMarker.new()
	marker._icon.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	marker._icon.no_depth_test = true
	marker._icon.render_priority = 4
	marker._icon.position.y = height
	marker._shape.position.y = 0.1
	marker._shape.scale = Vector3(radius, 1, radius)
	marker._shape.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	marker.add_child(marker._icon)
	marker.add_child(marker._shape)
	marker.visible = false
	entity.add_child(marker)
	return marker


## `effect` is null when there is none.
func show_effect(effect: EffectData) -> void:
	visible = effect != null
	if effect == null:
		return
	_icon.texture = UiTheme.icon(effect.id)
	if _icon.texture != null:
		_icon.pixel_size = ICON_SIZE / _icon.texture.get_height()
	_shape.mesh = _shape_of(effect.is_boost())


func _process(delta: float) -> void:
	if visible:
		_shape.rotation.y += delta


# A flat band of unit radius, shared by every unit.
static func _shape_of(is_boost: bool) -> Mesh:
	if not _shapes.has(is_boost):
		var tool := SurfaceTool.new()
		tool.begin(Mesh.PRIMITIVE_TRIANGLES)
		var steps := POINTS * 2
		for i in steps:
			if not is_boost and i % 4 == 3:
				continue
			var ends: Array[Vector2] = []
			for k in [i, i + 1]:
				var reach := 1.35 if is_boost and k % 2 == 0 else 1.0
				ends.append(Vector2.from_angle(TAU * k / steps) * reach)
			for corner: Vector2 in [ends[0], ends[1], ends[1] * 0.8, ends[0], ends[1] * 0.8, ends[0] * 0.8]:
				tool.add_vertex(Vector3(corner.x, 0, corner.y))
		var material := StandardMaterial3D.new()
		material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		material.cull_mode = BaseMaterial3D.CULL_DISABLED
		material.albedo_color = BOOST if is_boost else WEAKNESS
		tool.set_material(material)
		_shapes[is_boost] = tool.commit()
	return _shapes[is_boost]
