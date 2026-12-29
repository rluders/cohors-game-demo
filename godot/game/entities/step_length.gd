class_name StepLength
## How fast a figure has to walk so that its feet do not slide: the speed at which the standing foot moves back below it.
## Measured from the clip itself, so that new clips and other leg lengths need no numbers.

const SAMPLES := 48
## Part of the way up from the lowest place of the ankle to the highest, below which the foot stands.
const FLAT := 0.12
const FEET: Array[String] = ["foot.L", "foot.R"]

static var _known := {}


## Speed in metres per second for each clip of `fallback`, which also gives the value where nothing can be measured.
static func speeds(visual: Node3D, player: AnimationPlayer, asset_id: String, fallback: Dictionary) -> Dictionary:
	if asset_id.is_empty():
		return fallback
	if not _known.has(asset_id):
		var found := fallback.duplicate()
		var skeletons := visual.find_children("*", "Skeleton3D", true, false)
		for clip: StringName in fallback:
			if not skeletons.is_empty() and player.has_animation(clip):
				var speed := _measure(skeletons[0], player.get_animation(clip))
				if speed > 0.3:
					found[clip] = speed
		_known[asset_id] = found
	return _known[asset_id]


static func _measure(skeleton: Skeleton3D, clip: Animation) -> float:
	var tracks := {}
	for i in clip.get_track_count():
		var path := clip.track_get_path(i)
		if path.get_subname_count() > 0:
			tracks["%s/%d" % [path.get_subname(0), clip.track_get_type(i)]] = i
	var chains: Array[PackedInt32Array] = []
	for name in FEET:
		var bone := maxi(skeleton.find_bone(name), skeleton.find_bone(name.replace(".", "_")))
		var chain := PackedInt32Array()
		while bone >= 0:
			chain.append(bone)
			bone = skeleton.get_bone_parent(bone)
		if chain.is_empty():
			return 0.0
		chains.append(chain)
	var step := clip.length / SAMPLES
	var found: Array[float] = []
	for chain in chains:
		var places: Array[Vector3] = []
		for i in SAMPLES + 1:
			places.append(_place(skeleton, clip, tracks, chain, i * step))
		var heights := places.map(func(place: Vector3) -> float: return place.y)
		# The foot stands flat while its ankle is lowest; in the rest of the step it rolls or swings.
		var flat: float = lerpf(heights.min(), heights.max(), FLAT)
		for i in SAMPLES:
			if places[i].y < flat and places[i + 1].y < flat:
				found.append((places[i].z - places[i + 1].z) / step)
	if found.is_empty():
		return 0.0
	found.sort()
	return found[found.size() / 2]


static func _place(skeleton: Skeleton3D, clip: Animation, tracks: Dictionary, chain: PackedInt32Array, at: float) -> Vector3:
	var place := Transform3D.IDENTITY
	for bone in chain:
		var name := skeleton.get_bone_name(bone)
		var pose := skeleton.get_bone_rest(bone)
		var turn: int = tracks.get("%s/%d" % [name, Animation.TYPE_ROTATION_3D], -1)
		if turn >= 0:
			pose.basis = Basis(clip.rotation_track_interpolate(turn, at))
		var move: int = tracks.get("%s/%d" % [name, Animation.TYPE_POSITION_3D], -1)
		if move >= 0:
			pose.origin = clip.position_track_interpolate(move, at)
		place = pose * place
	return place.origin
