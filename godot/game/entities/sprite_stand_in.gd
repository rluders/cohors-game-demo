class_name SpriteStandIn
extends Sprite3D
## Shows the concept picture of a unit that has no model yet, upright towards the camera. The picture has one view,
## so it is only mirrored to follow the unit's facing.

# Units whose picture looks to the left; the others look to the right.
const FACES_LEFT: Array[StringName] = [&"storm_roc"]
const LYING_HEIGHT := 0.15
const SHADOW_COLOR := Color(0, 0, 0, 0.45)

static var _shadow_material: StandardMaterial3D

var _faces_left := false


static func create(picture: Texture2D, data: UnitData) -> SpriteStandIn:
	var sprite := SpriteStandIn.new()
	sprite._faces_left = data.id in FACES_LEFT
	sprite.texture = picture
	sprite.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	sprite.alpha_cut = SpriteBase3D.ALPHA_CUT_DISCARD
	sprite.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	sprite.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	sprite.pixel_size = height_of(picture, data) / picture.get_height()
	sprite.offset.y = picture.get_height() * 0.5
	sprite.add_child(_shadow(data, 0.05 - data.altitude))
	return sprite


## Height of the picture in metres: people by their height, everything else by its length.
static func height_of(picture: Texture2D, data: UnitData) -> float:
	if data.kind in [UnitData.Kind.WORKER, UnitData.Kind.SOLDIER]:
		return data.height
	return data.radius * 2.7 * picture.get_height() / picture.get_width()


## Lets the picture follow the pose of its unit, for one that lies on the ground, or turns it to the camera again.
func set_lying(value: bool) -> void:
	billboard = BaseMaterial3D.BILLBOARD_DISABLED if value else BaseMaterial3D.BILLBOARD_ENABLED
	position.z = LYING_HEIGHT if value else 0.0
	get_child(0).visible = not value
	set_process(not value)


func _process(_delta: float) -> void:
	var camera := get_viewport().get_camera_3d()
	if camera != null:
		var sideways: float = (get_parent() as Node3D).global_basis.z.dot(camera.global_basis.x)
		if absf(sideways) > 0.15:
			flip_h = (sideways < 0.0) != _faces_left


static func _shadow(data: UnitData, height: float) -> MeshInstance3D:
	if _shadow_material == null:
		var gradient := Gradient.new()
		gradient.set_color(0, SHADOW_COLOR)
		gradient.set_color(1, Color(SHADOW_COLOR, 0.0))
		var texture := GradientTexture2D.new()
		texture.gradient = gradient
		texture.fill = GradientTexture2D.FILL_RADIAL
		texture.fill_from = Vector2(0.5, 0.5)
		texture.fill_to = Vector2(1.0, 0.5)
		_shadow_material = StandardMaterial3D.new()
		_shadow_material.albedo_texture = texture
		_shadow_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		_shadow_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	var shadow := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2.ONE * data.radius * 3.0
	shadow.mesh = plane
	shadow.material_override = _shadow_material
	shadow.position.y = height
	return shadow
