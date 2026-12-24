class_name Ambience
extends Node3D
## Wind over the basin (VFX-WND-01): faint streaks and dust around the place the player looks at. Nothing without the
## wind pack.

const WIND_SCENES: Array[String] = [EffectPacks.WIND, EffectPacks.DUST]

var _camera: Camera3D


func setup(camera: Camera3D) -> void:
	_camera = camera
	for path in WIND_SCENES:
		var wind := EffectPacks.instantiate(path)
		if wind != null:
			add_child(wind)
	set_process(get_child_count() > 0)


# Particles stay where they are; only the place where new ones appear follows the view.
func _process(_delta: float) -> void:
	var forward := -_camera.global_basis.z
	var from := _camera.global_position
	global_position = from + forward * (from.y / -forward.y)
