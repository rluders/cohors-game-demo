extends SceneTree
## Measures how many animated units the game can draw, and what lighter meshes cost in picture quality.
##
##   godot --path . --script res://tools/crowd_bench.gd -- <model.glb|.tscn> <folder for pictures> <mode> [units]
##
## Modes: scenes   one scene with a skeleton for each unit, as the game does now
##        full     instances with baked animation, always the whole mesh
##        crowd    the same, with the lightest mesh whose error stays under a pixel, and lighter shadows
##        quality  compares the meshes of each zoom with a picture of four times the size

const FPS := 30.0
const ZOOMS: Array[float] = [18.0, 38.0, 60.0]
const MAX_ERROR_PX := 0.75
## Shadows are soft, so their mesh may be lighter.
const MAX_SHADOW_ERROR_PX := 2.0
const WARM_UP := 40
const FRAMES := 120
const SHADER := "shader_type spatial;
uniform sampler2D bones : filter_nearest, repeat_disable;
uniform sampler2D base : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D orm : filter_linear_mipmap_anisotropic;
uniform sampler2D bumps : hint_normal, filter_linear_mipmap_anisotropic;
uniform float now;
mat4 bone(int b, int row) {
	vec4 x = texelFetch(bones, ivec2(b * 3, row), 0), y = texelFetch(bones, ivec2(b * 3 + 1, row), 0), z = texelFetch(bones, ivec2(b * 3 + 2, row), 0);
	return transpose(mat4(x, y, z, vec4(0, 0, 0, 1)));
}
void vertex() {
	// INSTANCE_CUSTOM: first row of the clip, its frames, phase
	float at = mod(now * 30.0 + INSTANCE_CUSTOM.z, INSTANCE_CUSTOM.y);
	int first = int(INSTANCE_CUSTOM.x), a = first + int(at), b = first + (int(at) + 1) % int(INSTANCE_CUSTOM.y);
	mat4 pose = mat4(0.0);
	for (int i = 0; i < 4; i++) {
		if (CUSTOM1[i] > 0.0) {
			int j = int(CUSTOM0[i] + 0.5);
			pose += CUSTOM1[i] * (bone(j, a) * (1.0 - fract(at)) + bone(j, b) * fract(at));
		}
	}
	VERTEX = (pose * vec4(VERTEX, 1.0)).xyz;
	NORMAL = normalize(mat3(pose) * NORMAL);
	TANGENT = normalize(mat3(pose) * TANGENT);
	BINORMAL = normalize(mat3(pose) * BINORMAL);
}
void fragment() {
	ALBEDO = texture(base, UV).rgb;
	vec3 m = texture(orm, UV).rgb;
	AO = m.r;
	ROUGHNESS = m.g;
	METALLIC = m.b;
	NORMAL_MAP = texture(bumps, UV).rgb;
}"

var _camera: Camera3D
var _materials: Array[ShaderMaterial] = []
var _clips := {}  # name -> [first row, frames]
var _bones: ImageTexture
var _parts: Array = []  # for each mesh: {levels: [Mesh], errors: [metres], triangles: [int]}


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	_run.call_deferred(args[0], args[1], args[2], int(args[3]) if args.size() > 3 else 2000)


func _run(path: String, out: String, mode: String, units: int) -> void:
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	Engine.max_fps = 0
	_build_world(root)
	var model := _load(path)
	if mode == "scenes":
		await _scenes(model, units, out)
	else:
		_bake(model)
		if mode == "quality":
			await _quality(out)
		else:
			await _crowd(units, mode == "crowd", out)
	quit()


func _load(path: String) -> PackedScene:
	if path.begins_with("res://"):
		return load(path)
	var doc := GLTFDocument.new()
	var state := GLTFState.new()
	doc.append_from_file(path, state)
	var node := doc.generate_scene(state)
	for child in node.find_children("*", "", true, false):
		child.owner = node
	var packed := PackedScene.new()
	packed.pack(node)
	node.free()
	return packed


## The camera angle, sun and shadows of the match.
func _build_world(parent: Node) -> void:
	_camera = Camera3D.new()
	_camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	_camera.size = 60.0
	_camera.near = 1.0
	_camera.far = 450.0
	parent.add_child(_camera)
	_camera.rotation_degrees = Vector3(-35.264, 45, 0)
	_camera.position = _camera.basis.z * 150.0
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-50, -30, 0)
	sun.light_energy = 1.4
	sun.shadow_enabled = true
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL
	sun.directional_shadow_max_distance = 240.0
	parent.add_child(sun)
	var world := WorldEnvironment.new()
	world.environment = Environment.new()
	world.environment.background_mode = Environment.BG_COLOR
	world.environment.background_color = Color(0.35, 0.3, 0.24)
	world.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	world.environment.ambient_light_color = Color(0.75, 0.8, 0.9)
	world.environment.ambient_light_energy = 0.6
	parent.add_child(world)
	var ground := MeshInstance3D.new()
	ground.mesh = PlaneMesh.new()
	(ground.mesh as PlaneMesh).size = Vector2(400, 400)
	var soil := StandardMaterial3D.new()
	soil.albedo_color = Color(0.42, 0.35, 0.25)
	ground.material_override = soil
	parent.add_child(ground)


## Places that fill the visible ground, so that every unit is on the screen at the given zoom.
func _places(count: int, zoom: float) -> Array[Transform3D]:
	var wide := zoom * 16.0 / 9.0 * 0.96
	var deep := zoom / sin(deg_to_rad(35.264)) * 0.94
	var columns := int(ceil(sqrt(count * wide / deep)))
	var rows := int(ceil(float(count) / columns))
	var random := RandomNumberGenerator.new()
	random.seed = 7
	var out: Array[Transform3D] = []
	for i in count:
		var at := Vector3(((i % columns + 0.5) / columns - 0.5) * wide, 0, (((i / columns) + 0.5) / rows - 0.5) * deep)
		out.append(Transform3D(Basis(Vector3.UP, random.randf() * TAU), at.rotated(Vector3.UP, deg_to_rad(45))))
	return out


func _clip_of(i: int) -> StringName:
	return [&"move", &"attack", &"idle", &"run"][i % 4]


func _scenes(model: PackedScene, units: int, out: String) -> void:
	var i := 0
	for at in _places(units, 60.0):
		var node: Node3D = model.instantiate()
		root.add_child(node)
		node.transform = at
		var player: AnimationPlayer = node.find_children("*", "AnimationPlayer", true, false)[0]
		var clip := player.get_animation(_clip_of(i))
		clip.loop_mode = Animation.LOOP_LINEAR
		player.play(_clip_of(i))
		player.seek(fmod(i * 0.37, clip.length))
		i += 1
	await _measure("scenes", units, out)


## Samples every clip into a texture: three texels for each bone, one row for each frame.
func _bake(model: PackedScene) -> void:
	var node: Node3D = model.instantiate()
	root.add_child(node)
	var player: AnimationPlayer = node.find_children("*", "AnimationPlayer", true, false)[0]
	var skeleton: Skeleton3D = node.find_children("*", "Skeleton3D", true, false)[0]
	var meshes := node.find_children("*", "MeshInstance3D", true, false)
	var sources: Array = []  # a bone with its bind pose, or a node that hangs on a bone
	var starts: Array[int] = []
	for m: MeshInstance3D in meshes:
		starts.append(sources.size())
		if m.skin:
			for b in m.skin.get_bind_count():
				var bone := m.skin.get_bind_bone(b)
				if bone < 0:
					bone = skeleton.find_bone(m.skin.get_bind_name(b))
				sources.append([bone, m.skin.get_bind_pose(b)])
		else:
			sources.append(m)
	var rows: Array[PackedFloat32Array] = []
	player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	for clip in player.get_animation_list():
		var frames := maxi(1, int(player.get_animation(clip).length * FPS))
		_clips[StringName(clip)] = [rows.size(), frames]
		player.play(clip)
		for f in frames:
			player.seek(f / FPS, true)
			skeleton.force_update_all_bone_transforms()
			var row := PackedFloat32Array()
			for s: Variant in sources:
				var t: Transform3D
				if s is Node3D:
					t = node.global_transform.affine_inverse() * (s as Node3D).global_transform
				else:
					t = node.global_transform.affine_inverse() * skeleton.global_transform * skeleton.get_bone_global_pose(s[0]) * s[1]
				for axis in 3:
					row.append_array([t.basis.x[axis], t.basis.y[axis], t.basis.z[axis], t.origin[axis]])
			rows.append(row)
	var bytes := PackedByteArray()
	for row in rows:
		bytes.append_array(row.to_byte_array())
	_bones = ImageTexture.create_from_image(Image.create_from_data(sources.size() * 3, rows.size(), false, Image.FORMAT_RGBAF, bytes))
	for k in meshes.size():
		_parts.append(_levels(meshes[k], starts[k]))
	node.free()


func _levels(m: MeshInstance3D, first: int) -> Dictionary:
	var arrays := m.mesh.surface_get_arrays(0)
	var count: int = arrays[Mesh.ARRAY_VERTEX].size()
	var bones := PackedFloat32Array()
	var weights := PackedFloat32Array()
	var skinned := m.skin != null
	var each: int = arrays[Mesh.ARRAY_BONES].size() / count if skinned else 0
	for v in count:
		var total := 0.0
		for i in 4:
			total += arrays[Mesh.ARRAY_WEIGHTS][v * each + i] if skinned else 0.0
		for i in 4:
			bones.append(first + (arrays[Mesh.ARRAY_BONES][v * each + i] if skinned else 0))
			weights.append(arrays[Mesh.ARRAY_WEIGHTS][v * each + i] / maxf(total, 0.0001) if skinned else float(i == 0))
	var full: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var plain := arrays.duplicate()
	plain[Mesh.ARRAY_BONES] = null
	plain[Mesh.ARRAY_WEIGHTS] = null
	var importer := ImporterMesh.new()
	importer.add_surface(Mesh.PRIMITIVE_TRIANGLES, plain)
	importer.generate_lods(60.0, 25.0, [])
	plain[Mesh.ARRAY_CUSTOM0] = bones
	plain[Mesh.ARRAY_CUSTOM1] = weights
	var format := (Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT) | (Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM1_SHIFT)
	var source: BaseMaterial3D = m.get_active_material(0)
	var material := ShaderMaterial.new()
	material.shader = Shader.new()
	material.shader.code = SHADER
	material.set_shader_parameter("bones", _bones)
	material.set_shader_parameter("base", source.albedo_texture)
	material.set_shader_parameter("orm", source.roughness_texture)
	material.set_shader_parameter("bumps", source.normal_texture)
	_materials.append(material)
	var out := {"levels": [], "errors": [], "triangles": []}
	for level in importer.get_surface_lod_count(0) + 1:
		var index := full if level == 0 else importer.get_surface_lod_indices(0, level - 1)
		# Only the vertices that this level uses.
		var compact := _compact(plain, index)
		var mesh := ArrayMesh.new()
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, compact, [], {}, format)
		mesh.surface_set_material(0, material)
		out.levels.append(mesh)
		out.errors.append(0.0 if level == 0 else importer.get_surface_lod_size(0, level - 1))
		out.triangles.append(index.size() / 3)
	print("LEVELS ", m.name, " triangles ", out.triangles, " error in mm ", out.errors.map(func(e: float) -> float: return snappedf(e * 1000.0, 0.1)))
	return out


func _compact(arrays: Array, index: PackedInt32Array) -> Array:
	var map := {}
	var order := PackedInt32Array()
	var fresh := PackedInt32Array()
	for i in index:
		if not map.has(i):
			map[i] = order.size()
			order.append(i)
		fresh.append(map[i])
	var count: int = arrays[Mesh.ARRAY_VERTEX].size()
	var out := []
	out.resize(Mesh.ARRAY_MAX)
	for kind in [Mesh.ARRAY_VERTEX, Mesh.ARRAY_NORMAL, Mesh.ARRAY_TANGENT, Mesh.ARRAY_TEX_UV, Mesh.ARRAY_CUSTOM0, Mesh.ARRAY_CUSTOM1]:
		var from: Variant = arrays[kind]
		var to: Variant = from.duplicate()
		var width: int = from.size() / count
		to.resize(order.size() * width)
		for k in order.size():
			for w in width:
				to[k * width + w] = from[order[k] * width + w]
		out[kind] = to
	out[Mesh.ARRAY_INDEX] = fresh
	return out


## The lightest level whose shape error stays under the limit at this size on the screen.
func _level_for(part: Dictionary, metre_px: float, limit := MAX_ERROR_PX) -> int:
	var best := 0
	for i in part.levels.size():
		if part.errors[i] * metre_px <= limit:
			best = i
	return best


func _fill(parent: Node, places: Array[Transform3D], metre_px: float, light: bool) -> int:
	var triangles := 0
	for part: Dictionary in _parts:
		if not light:
			triangles += _add(parent, part, 0, places, GeometryInstance3D.SHADOW_CASTING_SETTING_ON)
			continue
		triangles += _add(parent, part, _level_for(part, metre_px), places, GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)
		_add(parent, part, _level_for(part, metre_px, MAX_SHADOW_ERROR_PX), places, GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY)
	return triangles


## Returns the number of triangles.
func _add(parent: Node, part: Dictionary, level: int, places: Array[Transform3D], shadows: GeometryInstance3D.ShadowCastingSetting) -> int:
	var multi := MultiMesh.new()
	multi.transform_format = MultiMesh.TRANSFORM_3D
	multi.use_custom_data = true
	multi.mesh = part.levels[level]
	multi.instance_count = places.size()
	for i in places.size():
		var clip: Array = _clips[_clip_of(i)]
		multi.set_instance_transform(i, places[i])
		multi.set_instance_custom_data(i, Color(clip[0], clip[1], fmod(i * 11.1, clip[1]), 0))
	var node := MultiMeshInstance3D.new()
	node.multimesh = multi
	node.custom_aabb = AABB(Vector3(-200, -5, -200), Vector3(400, 20, 400))
	node.cast_shadow = shadows
	parent.add_child(node)
	return part.triangles[level] * places.size()


func _crowd(units: int, light: bool, out: String) -> void:
	var name := "crowd" if light else "full"
	print("TRIANGLES ", name, " ", units, " ", _fill(root, _places(units, 60.0), root.size.y / 60.0, light))
	await _measure(name, units, out)


func _measure(name: String, units: int, out: String) -> void:
	var view := root.get_viewport_rid()
	RenderingServer.viewport_set_measure_render_time(view, true)
	var frame: Array[float] = []
	var gpu: Array[float] = []
	var draw_cpu: Array[float] = []
	var script: Array[float] = []
	var before := Time.get_ticks_usec()
	var begin := before
	for i in WARM_UP + FRAMES:
		for m in _materials:
			m.set_shader_parameter("now", i / 60.0)
		await process_frame
		var now := Time.get_ticks_usec()
		if i >= WARM_UP:
			frame.append((now - before) / 1000.0)
			gpu.append(RenderingServer.viewport_get_measured_render_time_gpu(view))
			draw_cpu.append(RenderingServer.viewport_get_measured_render_time_cpu(view))
			script.append(Performance.get_monitor(Performance.TIME_PROCESS) * 1000.0)
		before = now
		if now - begin > 35_000_000 and frame.size() > 10:
			break
	for list: Array[float] in [frame, gpu, draw_cpu, script]:
		list.sort()
	var middle := frame.size() / 2
	print("RESULT %s units %d at %s: frame %.1f ms (%.0f per second), worst of 20 %.1f, gpu %.1f, draw cpu %.1f, process %.1f, draws %d, drawn triangles %.1f M, video memory %.0f MB" % [
		name, units, root.size, frame[middle], 1000.0 / frame[middle], frame[int(frame.size() * 0.95)], gpu[middle], draw_cpu[middle], script[middle],
		RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME),
		RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME) / 1e6,
		RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED) / 1048576.0])
	root.get_texture().get_image().save_png("%s/bench-%s-%d.png" % [out, name, units])


## Error of the whole and of the lighter mesh against a picture of four times the size, at each zoom.
func _quality(out: String) -> void:
	for m in _materials:
		m.set_shader_parameter("now", 0.4)
	var size := Vector2i(960, 540)
	for zoom in ZOOMS:
		var pictures: Array[Image] = []
		var triangles: Array[int] = []
		# the pixel size is that of a 1080 line screen: half the lines show half the height
		for setup: Array in [[4, false], [1, false], [1, true]]:
			var view := SubViewport.new()
			view.size = size * int(setup[0])
			view.own_world_3d = true
			view.msaa_3d = Viewport.MSAA_2X
			view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
			root.add_child(view)
			_build_world(view)
			_camera.size = zoom / 2.0
			triangles.append(_fill(view, _places(40, zoom / 2.0), 1080.0 / zoom, setup[1]) / 40)
			for i in 6:
				await process_frame
			var image := view.get_texture().get_image()
			image.convert(Image.FORMAT_RGB8)
			if setup[0] > 1:
				for i in 2:
					image.resize(image.get_width() / 2, image.get_height() / 2, Image.INTERPOLATE_BILINEAR)
			pictures.append(image)
			view.free()
		pictures[1].save_png("%s/quality-%d-whole.png" % [out, zoom])
		pictures[2].save_png("%s/quality-%d-light.png" % [out, zoom])
		print("QUALITY zoom %d m: whole %d triangles, error %.2f; lighter %d triangles, error %.2f; between them %.2f (mean of 255)" % [
			zoom, triangles[1], _difference(pictures[0], pictures[1]), triangles[2], _difference(pictures[0], pictures[2]), _difference(pictures[1], pictures[2])])


func _difference(a: Image, b: Image) -> float:
	var x := a.get_data()
	var y := b.get_data()
	var total := 0
	for i in x.size():
		total += absi(x[i] - y[i])
	return float(total) / x.size()
