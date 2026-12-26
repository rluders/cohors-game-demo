class_name MapView
extends Node3D
## Draws a BattlefieldMap, and holds the ground collider that orders are picked on. The definition is the authority:
## art may replace what this draws, never what it describes.

const GROUND := preload("res://game/maps/ground.gdshader")
const SHORE_RANGE := 16.0
const RIDGE_FADE := 7.0
const NOISE_SIZE := 256
const ROCK_VARIANTS := 6
# Loaded when needed: a script that preloads a texture fails during the first import.
const DEAD_TREE := "res://assets/environment/dead_tree.res"
const BARK := "res://assets/environment/bark.png"
## Metres of ridge edge for each dead tree.
const TREE_SPACING := 13.0
const TUFTS := 5200
const PEBBLES := 700
const GRASS_COLORS: Array[Color] = [Color("7d7f3a"), Color("9a8740"), Color("667236")]

## The map from above, one pixel per metre, for the minimap.
var overview: ImageTexture

var _map: BattlefieldMap
var _noise: Image
var _random := RandomNumberGenerator.new()
# Scattered plants and pebbles, taken away where something is built: [MultiMesh, index, position].
var _loose: Array[Array] = []


func build(map: BattlefieldMap) -> void:
	_map = map
	_random.seed = 11
	_noise = _make_noise()
	_build_ground()
	_build_ridges()
	_build_pads()
	_build_low_walls()
	_scatter_shore()
	_scatter_loose()
	_plant_trees()
	_add_collider()


## Removes plants and pebbles under a new building.
func clear(area: Rect2) -> void:
	var kept: Array[Array] = []
	for item in _loose:
		if area.has_point(item[2]):
			(item[0] as MultiMesh).set_instance_transform(item[1], Transform3D(Basis.from_scale(Vector3.ONE * 0.001), Vector3(0, -5, 0)))
		else:
			kept.append(item)
	_loose = kept


func _make_noise() -> Image:
	var source := FastNoiseLite.new()
	source.seed = 5
	source.frequency = 0.02
	source.fractal_octaves = 4
	return source.get_seamless_image(NOISE_SIZE, NOISE_SIZE)


func _build_ground() -> void:
	var mask := Image.create_empty(_map.size.x, _map.size.y, false, Image.FORMAT_RGB8)
	var plan := Image.create_empty(_map.size.x, _map.size.y, false, Image.FORMAT_RGB8)
	for y in _map.size.y:
		for x in _map.size.x:
			var at := Vector2(x + 0.5, y + 0.5)
			var shore := _distance(at, _map.water)
			var ridge := _distance(at, _map.ridges)
			mask.set_pixel(x, y, Color(0.5 + shore / SHORE_RANGE, 1.0 - ridge / RIDGE_FADE, _wear(at)))
			var color: Color = VisualRegistry.TEXTURE_COLORS[&"dirt"].lerp(VisualRegistry.TEXTURE_COLORS[&"grass"], smoothstep(0.42, 0.6, _broad_noise(at)))
			if shore <= 0.0:
				color = VisualRegistry.TEXTURE_COLORS[&"shallows"].lerp(VisualRegistry.TEXTURE_COLORS[&"water"], clampf(-shore / 5.0, 0, 1))
			elif ridge <= 0.0:
				color = VisualRegistry.TEXTURE_COLORS[&"gravel"].lightened(0.12 * _broad_noise(at))
			elif _distance(at, _map.low_walls) <= 0.0:
				color = Color("c9c0a8")
			elif shore < 2.0:
				color = VisualRegistry.TEXTURE_COLORS[&"sand"]
			plan.set_pixel(x, y, color)
	overview = ImageTexture.create_from_image(plan)
	var material := ShaderMaterial.new()
	material.shader = GROUND
	material.set_shader_parameter("mask", ImageTexture.create_from_image(mask))
	var noise := _noise.duplicate()
	noise.generate_mipmaps()
	material.set_shader_parameter("noise", ImageTexture.create_from_image(noise))
	material.set_shader_parameter("map_size", Vector2(_map.size))
	for texture: StringName in [&"dirt", &"dirt_rocks", &"grass", &"gravel", &"sand", &"shallows", &"water"]:
		material.set_shader_parameter(texture, VisualRegistry.texture(texture))
	var plane := PlaneMesh.new()
	plane.size = _map.size
	var ground := MeshInstance3D.new()
	ground.name = "Ground"
	ground.mesh = plane
	ground.position = Vector3(_map.size.x / 2.0, 0, _map.size.y / 2.0)
	ground.material_override = material
	ground.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(ground)


# Columns of rock that fill each ridge and rise towards its middle.
func _build_ridges() -> void:
	var rocks: Array[Transform3D] = []
	for area in _map.ridges:
		var inside := Rect2(area).grow(-0.7)
		const STEP := 1.5
		var x := inside.position.x
		while x <= inside.end.x:
			var y := inside.position.y
			while y <= inside.end.y:
				var at := Vector2(x, y) + Vector2(_random.randf_range(-0.4, 0.4), _random.randf_range(-0.4, 0.4))
				var depth := -_rect_distance(at, area)
				var height := _map.ridge_height * (0.3 + 0.85 * smoothstep(0.0, 4.0, depth)) * _random.randf_range(0.65, 1.2)
				rocks.append(_standing(at, _random.randf_range(1.0, 1.5), height))
				y += STEP
			x += STEP
	_add_rocks(rocks, &"rock", 5.0)


func _build_pads() -> void:
	for area in _map.coastal_pads:
		var box := BoxMesh.new()
		box.size = Vector3(area.size.x, 0.06, area.size.y)
		var pad := MeshInstance3D.new()
		pad.mesh = box
		pad.material_override = VisualRegistry.surface(&"ancient", 5.0)
		var center := Rect2(area).get_center()
		pad.position = Vector3(center.x, 0.03, center.y)
		add_child(pad)


# Broken courses of ancient stone, one block per metre.
func _build_low_walls() -> void:
	for wall in _map.low_walls:
		for y in range(wall.position.y, wall.end.y):
			for x in range(wall.position.x, wall.end.x):
				var box := BoxMesh.new()
				var height := _map.low_wall_height * _random.randf_range(0.85, 1.12)
				box.size = Vector3(1, height, 1) * Vector3(_random.randf_range(0.86, 1.0), 1, _random.randf_range(0.86, 1.0))
				var block := MeshInstance3D.new()
				block.mesh = box
				block.material_override = VisualRegistry.surface(&"ancient", 2.5)
				block.position = Vector3(x + 0.5, height / 2.0 - 0.05, y + 0.5)
				block.rotation.y = _random.randf_range(-0.07, 0.07)
				add_child(block)


# Low rocks in the water along the shore, away from the places where ships are launched.
func _scatter_shore() -> void:
	var rocks: Array[Transform3D] = []
	for y in _map.size.y:
		for x in _map.size.x:
			var at := Vector2(x + 0.5, y + 0.5)
			var shore := _distance(at, _map.water)
			if shore < 0.0 and shore > -1.2 and _broad_noise(at * 3.0) > 0.47 and _random.randf() < 0.7 and _distance(at, _map.coastal_pads) > 5.0:
				rocks.append(_standing(at, _random.randf_range(0.5, 1.0), _random.randf_range(0.4, 1.3)))
	_add_rocks(rocks, &"rock", 4.0)


func _scatter_loose() -> void:
	var tufts: Array[Transform3D] = []
	var colors: Array[Color] = []
	for i in TUFTS:
		var at := _random_point()
		if _broad_noise(at) < 0.5 or not _is_open(at):
			continue
		var size := _random.randf_range(0.8, 1.7)
		tufts.append(Transform3D(Basis(Vector3.UP, _random.randf() * TAU).scaled(Vector3.ONE * size), Vector3(at.x, 0, at.y)))
		colors.append(GRASS_COLORS[_random.randi() % GRASS_COLORS.size()])
	var material := StandardMaterial3D.new()
	material.vertex_color_use_as_albedo = true
	material.vertex_color_is_srgb = true
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	# Lit blades turn black from one side; the shade is in their colours instead.
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_add_scatter(RockShapes.tuft(), tufts, colors, material, true)
	var pebbles: Array[Transform3D] = []
	for i in PEBBLES:
		var at := _random_point()
		if _is_open(at):
			pebbles.append(_standing(at, _random.randf_range(0.12, 0.38), _random.randf_range(0.12, 0.35)))
	_add_rocks(pebbles, &"rock", 3.0, true)


## Places for dead trees: on the edge of the ridges, where nobody can walk.
static func tree_spots(map: BattlefieldMap, random: RandomNumberGenerator) -> PackedVector2Array:
	var spots := PackedVector2Array()
	for area in map.ridges:
		var edge := Rect2(area).grow(-0.4)
		var length := 2.0 * (edge.size.x + edge.size.y)
		var along := random.randf_range(0.0, TREE_SPACING)
		while along < length:
			spots.append(_on_edge(edge, along))
			along += TREE_SPACING * random.randf_range(0.6, 1.5)
	return spots


func _plant_trees() -> void:
	var trees: Array[Transform3D] = []
	var colors: Array[Color] = []
	for at in tree_spots(_map, _random):
		var tilt := Basis(Vector3(_random.randf_range(-1, 1), 0, _random.randf_range(-1, 1)).normalized(), _random.randf_range(0.0, 0.14))
		var turn := Basis(Vector3.UP, _random.randf() * TAU)
		trees.append(Transform3D((tilt * turn).scaled(Vector3.ONE * _random.randf_range(0.6, 0.95)), Vector3(at.x, 0, at.y)))
		colors.append(Color("d9ccb4") * _random.randf_range(0.8, 1.1))
	var material := StandardMaterial3D.new()
	material.albedo_texture = load(BARK)
	material.vertex_color_use_as_albedo = true
	material.roughness = 0.95
	_add_scatter(load(DEAD_TREE) as Mesh, trees, colors, material, false)


# The point `along` metres around the rectangle.
static func _on_edge(area: Rect2, along: float) -> Vector2:
	for side: Array in [[area.position, Vector2.RIGHT, area.size.x], [area.position + Vector2(area.size.x, 0), Vector2.DOWN, area.size.y],
			[area.end, Vector2.LEFT, area.size.x], [area.position + Vector2(0, area.size.y), Vector2.UP, area.size.y]]:
		if along <= side[2]:
			return side[0] + side[1] * along
		along -= side[2]
	return area.position


func _add_collider() -> void:
	var body := StaticBody3D.new()
	body.name = "GroundBody"
	body.collision_layer = GameIds.LAYER_TERRAIN
	body.collision_mask = 0
	body.add_to_group("surface")
	var shape := BoxShape3D.new()
	shape.size = Vector3(_map.size.x, 1, _map.size.y)
	var collision := CollisionShape3D.new()
	collision.shape = shape
	collision.position = Vector3(_map.size.x / 2.0, -0.5, _map.size.y / 2.0)
	body.add_child(collision)
	add_child(body)


func _random_point() -> Vector2:
	return Vector2(_random.randf() * _map.size.x, _random.randf() * _map.size.y)


# Open ground without traffic: not water, ridge, base, deposit or objective.
func _is_open(at: Vector2) -> bool:
	return _distance(at, _map.water) > 1.5 and _distance(at, _map.ridges) > 0.3 and _distance(at, _map.low_walls) > 0.3 and _distance(at, _map.coastal_pads) > 0.5 and _wear(at) < 0.35


# 1 where feet have worn the ground: around bases, deposits and the Rift Site.
func _wear(at: Vector2) -> float:
	var worn := 1.0 - smoothstep(9.0, 16.0, at.distance_to(_map.rift_site))
	for start in _map.starts:
		worn = maxf(worn, 1.0 - smoothstep(9.0, 20.0, at.distance_to(start)))
	for node in _map.materials_nodes + _map.aether_nodes:
		worn = maxf(worn, 1.0 - smoothstep(3.0, 8.0, at.distance_to(node)))
	return worn


# The same noise as `broad` in the ground shader.
func _broad_noise(at: Vector2) -> float:
	var pixel := Vector2i(at / 90.0 * NOISE_SIZE)
	return _noise.get_pixel(posmod(pixel.x, NOISE_SIZE), posmod(pixel.y, NOISE_SIZE)).r


# A one-metre rock scaled and turned to the given size.
func _standing(at: Vector2, radius: float, height: float) -> Transform3D:
	return Transform3D(Basis(Vector3.UP, _random.randf() * TAU) * Basis.from_scale(Vector3(radius, height, radius)), Vector3(at.x, -0.05, at.y))


func _add_rocks(rocks: Array[Transform3D], texture: StringName, metres: float, loose := false) -> void:
	for variant in ROCK_VARIANTS:
		var own: Array[Transform3D] = []
		var colors: Array[Color] = []
		for i in range(variant, rocks.size(), ROCK_VARIANTS):
			own.append(rocks[i])
			colors.append(Color(0.74, 0.76, 0.8) * _random.randf_range(0.8, 1.2))
		_add_scatter(RockShapes.rock(variant, 1.0, 1.0), own, colors, VisualRegistry.surface(texture, metres), loose)


func _add_scatter(mesh: Mesh, transforms: Array[Transform3D], colors: Array[Color], material: Material, loose: bool) -> void:
	var multi := MultiMesh.new()
	multi.transform_format = MultiMesh.TRANSFORM_3D
	multi.use_colors = true
	multi.mesh = mesh
	multi.instance_count = transforms.size()
	for i in transforms.size():
		multi.set_instance_transform(i, transforms[i])
		multi.set_instance_color(i, colors[i])
		if loose:
			_loose.append([multi, i, Vector2(transforms[i].origin.x, transforms[i].origin.z)])
	var instance := MultiMeshInstance3D.new()
	instance.multimesh = multi
	instance.material_override = material
	add_child(instance)


# Distance to the nearest of the areas; negative inside one.
static func _distance(at: Vector2, areas: Array[Rect2i]) -> float:
	var nearest := INF
	for area in areas:
		nearest = minf(nearest, _rect_distance(at, area))
	return nearest


static func _rect_distance(at: Vector2, area: Rect2i) -> float:
	var half := Vector2(area.size) / 2.0
	var offset := (at - Vector2(area.position) - half).abs() - half
	return offset.max(Vector2.ZERO).length() + minf(maxf(offset.x, offset.y), 0.0)
