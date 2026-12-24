class_name RockShapes
## Faceted meshes for terrain dressing: basalt-like rocks, crystals, grass tufts and the arches of the Rift Site.
## They stand in for the environment kit (ENV-RB-01 to 08) and are the same on every run.


## An irregular column with a bevelled, tilted top, standing on the ground.
static func rock(variant: int, radius: float, height: float) -> ArrayMesh:
	var random := RandomNumberGenerator.new()
	random.seed = 100 + variant
	var sides := random.randi_range(5, 7)
	var tilt := Vector2(random.randf_range(-0.3, 0.3), random.randf_range(-0.3, 0.3)) * height * 0.5
	var rings: Array[PackedVector3Array] = [PackedVector3Array(), PackedVector3Array(), PackedVector3Array()]
	for i in sides:
		var angle := TAU * (i + random.randf_range(-0.25, 0.25)) / sides
		var out := Vector2(cos(angle), sin(angle)) * radius * random.randf_range(0.85, 1.15)
		var top := height * random.randf_range(0.92, 1.0) + out.dot(tilt) / maxf(radius, 0.01) * 0.5
		rings[0].append(Vector3(out.x * 1.08, 0, out.y * 1.08))
		rings[1].append(Vector3(out.x, top * 0.86, out.y))
		rings[2].append(Vector3(out.x * 0.8, top, out.y * 0.8))
	return _loft(rings, true)


static func crystal(radius: float, height: float) -> ArrayMesh:
	var rings: Array[PackedVector3Array] = [PackedVector3Array(), PackedVector3Array(), PackedVector3Array()]
	for i in 6:
		var out := Vector3(cos(TAU * i / 6), 0, sin(TAU * i / 6)) * radius
		rings[0].append(out * 0.75)
		rings[1].append(out + Vector3.UP * height * 0.7)
		rings[2].append(out * 0.04 + Vector3.UP * height)
	# Dark at the foot, clear at the tip.
	return _loft(rings, true, func(point: Vector3) -> Color: return Color.WHITE * clampf(0.3 + 0.75 * point.y / height, 0.0, 1.0))


## A claw that leans out from the origin along +X and curls back at the top.
static func arch(reach: float, height: float, width: float) -> ArrayMesh:
	var rings: Array[PackedVector3Array] = []
	const STEPS := 9
	for step in STEPS + 1:
		var t := float(step) / STEPS
		var angle := lerpf(-0.9, 1.75, t)
		var center := Vector3(reach * (cos(angle) - cos(-0.9)) + reach * 0.35, height * (sin(angle) - sin(-0.9)) / (1.0 - sin(-0.9)), 0)
		var outward := Vector3(cos(angle), sin(angle), 0)
		var thickness := width * lerpf(1.0, 0.45, t) * (1.0 if step % 2 == 0 else 0.86)
		var ring := PackedVector3Array()
		for corner: Vector2 in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)]:
			ring.append(center + outward * corner.x * thickness * 0.6 + Vector3.BACK * corner.y * thickness * 0.5)
		rings.append(ring)
	return _loft(rings, true)


## A few blades; the colour of the instance tints them.
static func tuft() -> ArrayMesh:
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	tool.set_normal(Vector3.UP)
	for i in 11:
		var angle := i * 2.4
		var out := Vector3(cos(angle), 0, sin(angle))
		var side := Vector3(-out.z, 0, out.x) * 0.045
		var foot := out * 0.08
		for point: Array in [[foot - side, 0.45], [foot + side, 0.45], [out * (0.22 + 0.03 * (i % 4)) + Vector3.UP * (0.3 + 0.06 * (i % 3)), 1.15]]:
			tool.set_color(Color.WHITE * point[1])
			tool.add_vertex(point[0])
	return tool.commit()


## Joins rings of equal size with flat-shaded faces, and closes the last one.
static func _loft(rings: Array[PackedVector3Array], closed: bool, color := Callable()) -> ArrayMesh:
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	tool.set_smooth_group(-1)
	tool.set_color(Color.WHITE)
	var count := rings[0].size()
	var middle := Vector3.ZERO
	for ring in rings:
		for point in ring:
			middle += point / (count * rings.size())
	for r in rings.size() - 1:
		var axis := Vector3.ZERO
		for point in rings[r] + rings[r + 1]:
			axis += point / (count * 2)
		for i in count:
			var j := (i + 1) % count
			_face(tool, rings[r][i], rings[r + 1][i], rings[r + 1][j], axis, color)
			_face(tool, rings[r][i], rings[r + 1][j], rings[r][j], axis, color)
	if closed:
		for i in range(1, count - 1):
			_face(tool, rings[-1][0], rings[-1][i], rings[-1][i + 1], middle, color)
	tool.generate_normals()
	return tool.commit()


# Godot's front faces are clockwise, so the normal of a face is on the side opposite to the cross product.
static func _face(tool: SurfaceTool, a: Vector3, b: Vector3, c: Vector3, inside: Vector3, color: Callable) -> void:
	var points := [a, b, c] if (b - a).cross(c - a).dot(a - inside) < 0.0 else [a, c, b]
	for point: Vector3 in points:
		if color.is_valid():
			tool.set_color(color.call(point))
		tool.add_vertex(point)
