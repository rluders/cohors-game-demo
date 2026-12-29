class_name AssetLook
## What all models have in common, whoever made them: one shader (asset.gdshader), and the smoke and fire that must move
## and therefore is never modelled. Everything that belongs to one asset stands in LOOKS.

const SHADER := preload("res://game/entities/asset.gdshader")
const CLANS_PREFIX := "o-cln"

## Buildings are made from one picture, which shows the front on the right and the left side. The match looks from the other
## corner, so they are turned until it sees exactly what the picture showed. No rule of the game depends on their front.
const BUILDING_TURN := PI / 2

## By asset id. "tone" and "colourfulness" even a model out against its faction (tools/lineup.gd measures them).
## "wings", "legs": see asset.gdshader.
## "effects": what rises from the model, [effect, position in metres, size in metres].
const LOOKS := {
	"o-cln-bld-02": {"effects": [
		[&"smoke", Vector3(-0.54, 3.3, -1.08), 0.8], [&"embers", Vector3(-0.54, 3.3, -1.08), 0.6],
		[&"fire", Vector3(0.45, 0.3, 1.15), 0.5], [&"fire", Vector3(0.95, 0.3, 1.15), 0.45], [&"embers", Vector3(0.6, 0.6, 1.3), 0.6]]},
	"o-cln-bld-01": {"effects": [[&"fire", Vector3(-0.71, 3.7, -0.97), 0.9], [&"embers", Vector3(-0.71, 3.9, -0.97), 0.9]]},
	"o-cln-bld-03": {"effects": [[&"fire", Vector3(2.54, 3.0, 0.61), 0.7], [&"smoke", Vector3(2.54, 3.5, 0.61), 0.5]]},
	"o-cln-unit-06": {"colourfulness": 1.1, "wings": Vector4(0.8, 1.6, 1.15, 0.6)},
	"o-cln-unit-04": {"legs": Vector4(0.6, 1.5, 1.3, 0.35)},
	"h-dom-unit-06": {"effects": [[&"exhaust", Vector3(-0.44, 0.57, -1.8), 0.2], [&"exhaust", Vector3(0.45, 0.57, -1.8), 0.2]]},
	"h-dom-unit-04": {"tone": 0.85, "effects": [[&"exhaust", Vector3(0.0, 0.95, -1.75), 0.3]]},
}

static var _materials := {}


## Gives a model of an asset the shared look. Models without textures are left alone.
static func dress(model: Node3D, asset_id: String) -> void:
	var id := asset_id.to_lower()
	if id.contains("-bld-"):
		model.rotation.y = BUILDING_TURN
	for mesh: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
		for i in mesh.mesh.get_surface_count() if mesh.mesh != null else 0:
			var source := mesh.get_active_material(i) as BaseMaterial3D
			if source != null and source.albedo_texture != null:
				mesh.set_surface_override_material(i, _material(source, id))
	for effect: Array in LOOKS.get(id, {}).get("effects", []):
		var node := AssetEffect.create(effect[0], effect[2])
		if node != null:
			node.position = effect[1]
			model.add_child(node)


## The parts of a model that the shader moves, by its wings or legs; empty for most.
static func moving_parts(model: Node3D, asset_id: String) -> Array[GeometryInstance3D]:
	var found: Array[GeometryInstance3D] = []
	var look: Dictionary = LOOKS.get(asset_id.to_lower(), {})
	if look.has("wings") or look.has("legs"):
		found.assign(model.find_children("*", "MeshInstance3D", true, false))
	return found


# One material for all copies of a model, so that they are still drawn together.
static func _material(source: BaseMaterial3D, id: String) -> ShaderMaterial:
	if not _materials.has(source):
		var look: Dictionary = LOOKS.get(id, {})
		var made := ShaderMaterial.new()
		made.shader = SHADER
		made.set_shader_parameter("base", source.albedo_texture)
		if source.normal_enabled and source.normal_texture != null:
			made.set_shader_parameter("bumps", source.normal_texture)
			made.set_shader_parameter("bump_depth", source.normal_scale)
		var packed := source.roughness_texture if source.roughness_texture != null else source.metallic_texture
		if packed != null:
			made.set_shader_parameter("orm", packed)
		made.set_shader_parameter("is_fire", 1.0 if id.begins_with(CLANS_PREFIX) else 0.0)
		if id.contains("-unit-"): # on something as low as a unit, the dust of a building would cover the legs
			made.set_shader_parameter("dust", 0.25)
			made.set_shader_parameter("dust_height", 0.3)
		for name: String in ["tone", "colourfulness", "glow", "wings", "legs"]:
			if look.has(name):
				made.set_shader_parameter(name, look[name])
		_materials[source] = made
	return _materials[source]
