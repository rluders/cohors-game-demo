class_name VisualRegistry
## The one place that turns an asset id into something visible. An approved asset in res://assets/ comes first,
## then an unapproved candidate in res://assets/preview/ (tools/preview_assets.py), then a greybox with the right
## size, so gameplay never waits for art and art never needs a code change.

const ROOTS: Array[String] = ["res://assets/", "res://assets/preview/"]
const FACTION_COLORS := {GameIds.DOMINION: Color("4a90d9"), GameIds.CLANS: Color("c93a2f")}
const NEUTRAL_COLOR := Color("9aa0a6")
const RESOURCE_COLORS := {GameIds.MATERIALS: Color("a9b0b8"), GameIds.AETHER: Color("2fd0e6")}
## Terrain and prop textures, with the plain colour used until they exist.
const TEXTURE_COLORS := {
	&"dirt": Color("7a6047"), &"dirt_rocks": Color("75604a"), &"grass": Color("6d6838"), &"gravel": Color("4c4a49"),
	&"rock": Color("6a6059"), &"sand": Color("b08d5f"), &"shallows": Color("2f6a68"), &"water": Color("123c52"),
	&"ancient": Color("6a5f58"), &"ore": Color("777c84"),
}

## Whether models that are not approved yet are shown. Published pictures switch it off.
static var shows_preview_models := true
static var _materials := {}
static var _surfaces := {}
static var _flat_textures := {}
static var _pictures := {}


## The path of an asset below its root, or "" when there is none yet.
static func find(relative: String) -> String:
	for root in ROOTS:
		if ResourceLoader.exists(root + relative):
			return root + relative
	return ""


static func model_path(asset_id: String) -> String:
	var key := asset_id.to_lower()
	var path := find("models/%s/%s.glb" % [key, key])
	return path if shows_preview_models or not path.begins_with(ROOTS[1]) else ""


static func has_model(asset_id: String) -> bool:
	return not model_path(asset_id).is_empty()


## Head or overview of a unit or building for the interface; null when there is none yet.
static func portrait(asset_id: String) -> Texture2D:
	return _texture_or_null("portraits/%s.webp" % asset_id.to_lower())


static func picture(name: String) -> Texture2D:
	return _texture_or_null("pictures/%s.webp" % name)


static func _texture_or_null(relative: String) -> Texture2D:
	var path := find(relative)
	return null if path.is_empty() else mipmapped(path)


## A picture that stays clean when it is drawn much smaller. Pictures are imported without mipmaps.
static func mipmapped(path: String) -> Texture2D:
	if not _pictures.has(path):
		var image := (load(path) as Texture2D).get_image()
		if image.is_compressed():
			image.decompress()
		image.generate_mipmaps()
		_pictures[path] = ImageTexture.create_from_image(image)
	return _pictures[path]


## A repeating texture of TEXTURE_COLORS.
static func texture(name: StringName) -> Texture2D:
	var found := _texture_or_null("textures/%s.webp" % name)
	if found != null:
		return found
	if not _flat_textures.has(name):
		var image := Image.create_empty(4, 4, false, Image.FORMAT_RGB8)
		image.fill(TEXTURE_COLORS[name])
		_flat_textures[name] = ImageTexture.create_from_image(image)
	return _flat_textures[name]


## A material that projects a texture on any mesh, `metres` per repeat. Instance colours tint it.
static func surface(name: StringName, metres: float) -> StandardMaterial3D:
	var key := "%s:%s" % [name, metres]
	if not _surfaces.has(key):
		var created := StandardMaterial3D.new()
		created.albedo_texture = texture(name)
		created.uv1_triplanar = true
		created.uv1_world_triplanar = true
		created.uv1_scale = Vector3.ONE / metres
		created.vertex_color_use_as_albedo = true
		created.roughness = 0.9
		_surfaces[key] = created
	return _surfaces[key]


## Every file a match between both factions shows, for loading ahead.
static func preload_paths(catalog: ContentCatalog) -> PackedStringArray:
	var paths := PackedStringArray()
	for faction in GameIds.FACTIONS:
		for data in catalog.buildings_of(faction):
			paths.append(model_path(data.asset_id))
			paths.append(find("portraits/%s.webp" % data.asset_id.to_lower()))
			for id in data.produces:
				var asset_id := catalog.unit(id).asset_id
				paths.append(model_path(asset_id))
				paths.append(find("portraits/%s.webp" % asset_id.to_lower()))
				paths.append(find("sprites/%s.webp" % asset_id.to_lower()))
	for name: StringName in TEXTURE_COLORS:
		paths.append(find("textures/%s.webp" % name))
	return PackedStringArray(Array(paths).filter(func(path: String) -> bool: return not path.is_empty()))


static func _model(asset_id: String) -> Node3D:
	var model: Node3D = load(model_path(asset_id)).instantiate()
	AssetLook.dress(model, asset_id)
	return model


static func unit(data: UnitData) -> Node3D:
	if has_model(data.asset_id):
		return _model(data.asset_id)
	var root := Node3D.new()
	var picture_path := find("sprites/%s.webp" % data.asset_id.to_lower())
	if not picture_path.is_empty():
		root.add_child(SpriteStandIn.create(mipmapped(picture_path), data))
		return root
	var color: Color = FACTION_COLORS[data.faction]
	var width := data.radius * 1.4
	match data.kind:
		UnitData.Kind.WORKER, UnitData.Kind.SOLDIER:
			var body := CapsuleMesh.new()
			body.radius = data.radius * 0.8
			body.height = data.height
			_add(root, body, Vector3(0, data.height / 2, 0), color if data.kind == UnitData.Kind.SOLDIER else color.lightened(0.5))
			# The weapon shows the facing and, by its length, the role.
			var length := clampf(data.attack_range * 0.12, 0.3, 1.4)
			_add(root, _box(Vector3(0.14, 0.14, length)), Vector3(data.radius * 0.7, data.height * 0.6, length / 2), color.darkened(0.6))
		_ when data.domain == GameIds.AIR:
			_add(root, _box(Vector3(0.7, 0.5, data.radius * 2)), Vector3(0, data.height / 2, 0), color)
			_add(root, _box(Vector3(data.radius * 2.6, 0.12, 0.9)), Vector3(0, data.height / 2, -0.2), color.darkened(0.3))
		_:
			_add(root, _box(Vector3(width, data.height * 0.55, data.radius * 2)), Vector3(0, data.height * 0.28, 0), color)
			_add(root, _box(Vector3(width * 0.6, data.height * 0.4, data.radius)), Vector3(0, data.height * 0.7, -0.2), color.darkened(0.25))
			_add(root, _box(Vector3(0.25, 0.25, data.radius * 1.3)), Vector3(0, data.height * 0.75, data.radius * 0.8), color.darkened(0.6))
	return root


## How high the shown unit reaches above its own position, for what floats above it.
static func unit_height(data: UnitData) -> float:
	var path := "" if has_model(data.asset_id) else find("sprites/%s.webp" % data.asset_id.to_lower())
	return data.height if path.is_empty() else maxf(data.height, SpriteStandIn.height_of(load(path), data) * 0.95)


static func building(data: BuildingData) -> Node3D:
	if has_model(data.asset_id):
		return _model(data.asset_id)
	var root := Node3D.new()
	var color: Color = FACTION_COLORS[data.faction]
	var size := Vector3(data.footprint.x, 0, data.footprint.y)
	var height := 2.0 + data.max_health / 500.0
	_add(root, _box(Vector3(size.x, 0.1, size.z)), Vector3(0, 0.05, 0), color.darkened(0.65))
	_add(root, _box(Vector3(size.x * 0.8, height, size.z * 0.8)), Vector3(0, height / 2, 0), Color("8d9299") if data.faction == GameIds.DOMINION else Color("6b5a4a"))
	_add(root, _box(Vector3(size.x * 0.82, 0.4, size.z * 0.82)), Vector3(0, height * 0.75, 0), color)
	# The door marks the front (+Z), as in the asset briefs.
	_add(root, _box(Vector3(size.x * 0.3, height * 0.4, 0.2)), Vector3(0, height * 0.2, size.z * 0.4), color.darkened(0.7))
	var label := Label3D.new()
	label.text = data.display_name
	label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	label.font_size = 96
	label.outline_size = 24
	label.pixel_size = 0.01
	label.position.y = height + 1.2
	root.add_child(label)
	return root


static func resource_node(type: StringName) -> Node3D:
	var root := Node3D.new()
	var random := RandomNumberGenerator.new()
	random.seed = 7
	for i in 9:
		var angle := i * 2.4
		var reach := 0.35 + 0.1 * i
		var rock := RockShapes.rock(i, 0.34, random.randf_range(0.25, 0.6))
		var material_name := &"rock" if type == GameIds.AETHER or i % 3 == 0 else &"ore"
		_add_shape(root, rock, Vector3(cos(angle) * reach, 0, sin(angle) * reach), surface(material_name, 2.5))
	if type == GameIds.AETHER:
		for i in 7:
			var angle := i * 0.9
			var reach := 0.0 if i == 0 else 0.55
			var height := 2.3 if i == 0 else random.randf_range(0.8, 1.5)
			var crystal := _add_shape(root, RockShapes.crystal(height * 0.16, height), Vector3(cos(angle) * reach, 0, sin(angle) * reach), aether())
			crystal.rotation = Vector3(sin(angle) * reach * 0.8, angle, -cos(angle) * reach * 0.8)
	else:
		for i in 4:
			var angle := 0.6 + i * 1.6
			var ore := _add_shape(root, RockShapes.rock(20 + i, 0.5, 0.9 + 0.35 * (i % 2)), Vector3(cos(angle) * 0.5, 0, sin(angle) * 0.5), surface(&"ore", 2.0))
			ore.rotation = Vector3(0.25 * sin(angle), angle, -0.25 * cos(angle))
	return root


## Glowing crystal.
static func aether() -> StandardMaterial3D:
	if not _surfaces.has("aether"):
		var created := StandardMaterial3D.new()
		created.albedo_color = Color("63e4f6")
		created.emission_enabled = true
		created.emission = Color("0a7f9c")
		created.emission_energy_multiplier = 0.3
		created.vertex_color_use_as_albedo = true
		created.roughness = 0.12
		_surfaces["aether"] = created
	return _surfaces["aether"]


static func material(color: Color) -> StandardMaterial3D:
	if not _materials.has(color):
		var created := StandardMaterial3D.new()
		created.albedo_color = color
		created.roughness = 0.85
		_materials[color] = created
	return _materials[color]


static func _box(size: Vector3) -> BoxMesh:
	var box := BoxMesh.new()
	box.size = size
	return box


static func _add(root: Node3D, mesh: Mesh, at: Vector3, color: Color) -> void:
	var instance := MeshInstance3D.new()
	instance.mesh = mesh
	instance.position = at
	instance.material_override = material(color)
	root.add_child(instance)


static func _add_shape(root: Node3D, mesh: Mesh, at: Vector3, surface_material: Material) -> MeshInstance3D:
	var instance := MeshInstance3D.new()
	instance.mesh = mesh
	instance.position = at
	instance.material_override = surface_material
	root.add_child(instance)
	return instance
