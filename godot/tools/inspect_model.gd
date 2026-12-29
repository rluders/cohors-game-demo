extends SceneTree
## Loads a GLB with Godot's own importer and prints one line: MODEL {json}. The asset factory runs it on every export.
##
##     godot --headless --path godot --script res://tools/inspect_model.gd -- <file.glb> [height in metres]

## The parts of CrimsonSkeleton that every figure has, with their parents (art-production/blender/factory/skeleton.py).
const SKELETON := {
	"root": "",
	"hips": "root",
	"spine": "hips",
	"chest": "spine",
	"neck": "chest",
	"head": "neck",
	"shoulder.L": "chest",
	"upper_arm.L": "shoulder.L",
	"forearm.L": "upper_arm.L",
	"hand.L": "forearm.L",
	"fingers.L": "hand.L",
	"thigh.L": "hips",
	"shin.L": "thigh.L",
	"foot.L": "shin.L",
	"toe.L": "foot.L",
	"shoulder.R": "chest",
	"upper_arm.R": "shoulder.R",
	"forearm.R": "upper_arm.R",
	"hand.R": "forearm.R",
	"fingers.R": "hand.R",
	"thigh.R": "hips",
	"shin.R": "thigh.R",
	"foot.R": "shin.R",
	"toe.R": "foot.R",
}


func _init() -> void:
	var args := OS.get_cmdline_user_args()
	var problems: Array[String] = []
	var result := {"bones": 0, "animations": [], "height": 0.0, "triangles": 0, "problems": problems}
	var document := GLTFDocument.new()
	var state := GLTFState.new()
	var root: Node = null
	if args.is_empty() or document.append_from_file(args[0], state) != OK:
		problems.append("Godot cannot read the file")
	else:
		root = document.generate_scene(state)
	if root != null:
		_inspect(root, result, problems)
		if args.size() > 1 and args[1].to_float() > 0.0 and absf(result.height / args[1].to_float() - 1.0) > 0.15:
			problems.append("height %.2f m instead of %s m" % [result.height, args[1]])
		root.free()
	elif problems.is_empty():
		problems.append("Godot made no scene from the file")
	print("MODEL ", JSON.stringify(result))
	quit()


func _inspect(root: Node, result: Dictionary, problems: Array[String]) -> void:
	var bounds := AABB()
	for part: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
		var mesh := part.mesh
		var box := _global(part, root) * mesh.get_aabb()
		bounds = box if bounds.size == Vector3.ZERO else bounds.merge(box)
		for surface in mesh.get_surface_count():
			result.triangles += mesh.surface_get_array_index_len(surface) / 3
			var material := mesh.surface_get_material(surface) as BaseMaterial3D
			if material == null or material.albedo_texture == null:
				problems.append("%s has no base colour texture" % part.name)
	var skeleton: Skeleton3D = null
	for found: Skeleton3D in root.find_children("*", "Skeleton3D", true, false):
		skeleton = found
		result.bones += found.get_bone_count()
	if skeleton != null:
		for bone in SKELETON:
			var at := skeleton.find_bone(bone)
			if at < 0:
				problems.append("the skeleton has no bone %s" % bone)
			elif SKELETON[bone] != "" and skeleton.get_bone_name(skeleton.get_bone_parent(at)) != SKELETON[bone]:
				problems.append("the bone %s does not hang on %s" % [bone, SKELETON[bone]])
	for player: AnimationPlayer in root.find_children("*", "AnimationPlayer", true, false):
		for clip in player.get_animation_list():
			result.animations.append(clip)
			if player.get_animation(clip).get_track_count() == 0:
				problems.append("the clip %s is empty" % clip)
			elif skeleton != null:
				_play(player.get_animation(clip), clip, skeleton, player.get_node_or_null(player.root_node), problems)
	result.height = bounds.size.y
	result.size = [bounds.size.x, bounds.size.y, bounds.size.z]
	if bounds.size == Vector3.ZERO:
		problems.append("the file has no mesh")


## Puts the skeleton into the poses of a clip, as playing it does. Every track must find its bone, and something must move.
func _play(animation: Animation, clip: String, skeleton: Skeleton3D, base: Node, problems: Array[String]) -> void:
	var moved := 0.0
	for track in animation.get_track_count():
		var path := animation.track_get_path(track)
		var bone := skeleton.find_bone(path.get_concatenated_subnames())
		if bone < 0 or base == null or base.get_node_or_null(NodePath(path.get_concatenated_names())) != skeleton:
			problems.append("the clip %s moves %s, which does not exist" % [clip, path])
			continue
		if animation.track_get_type(track) != Animation.TYPE_ROTATION_3D:
			continue
		var first := animation.rotation_track_interpolate(track, 0.0)
		for step in 5:
			var turn := animation.rotation_track_interpolate(track, animation.length * step / 4.0)
			if not turn.is_finite():
				problems.append("the clip %s has broken keys on %s" % [clip, path])
				break
			skeleton.set_bone_pose_rotation(bone, turn)
			moved = maxf(moved, first.angle_to(turn))
	skeleton.reset_bone_poses()
	if moved < 0.01:
		problems.append("nothing moves in the clip %s" % clip)


func _global(node: Node3D, root: Node) -> Transform3D:
	var total := node.transform
	var parent := node.get_parent()
	while parent != null and parent != root.get_parent():
		if parent is Node3D:
			total = (parent as Node3D).transform * total
		parent = parent.get_parent()
	return total
