class_name Shell
extends Node3D
## What a cannon fires: a dark shell with a burning base, drawn while it flies (VFX-PRJ-01).

const LENGTH := 0.5
const RADIUS := 0.08
const BODY := Color("4a4338")
const FIRE := Color(1.0, 0.62, 0.25)

static var _meshes: Array[Mesh] = []


static func scene() -> PackedScene:
	var root := Shell.new()
	var packed := PackedScene.new()
	packed.pack(root)
	root.free()
	return packed


func _ready() -> void:
	if _meshes.is_empty():
		_meshes = [_cylinder(RADIUS * 0.3, RADIUS, LENGTH, BODY, false), _cylinder(RADIUS * 0.8, 0.01, LENGTH * 1.6, FIRE, true)]
	for i in 2:
		var part := MeshInstance3D.new()
		part.mesh = _meshes[i]
		part.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		# A cylinder stands; the shell flies along -Z.
		part.rotation.x = -PI / 2.0
		part.position.z = LENGTH * 1.3 * i
		add_child(part)


static func _cylinder(top: float, bottom: float, height: float, color: Color, is_bright: bool) -> CylinderMesh:
	var mesh := CylinderMesh.new()
	mesh.top_radius = top
	mesh.bottom_radius = bottom
	mesh.height = height
	mesh.radial_segments = 8
	mesh.rings = 1
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED if is_bright else BaseMaterial3D.SHADING_MODE_PER_PIXEL
	mesh.material = material
	return mesh
