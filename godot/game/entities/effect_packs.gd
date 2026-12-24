class_name EffectPacks
## Effect scenes from packs that may not be redistributed (vfx.lock.json, tools/sync_vfx.py). A pack that is not
## installed gives null, and the caller draws something simpler, so the game never needs one.

const EXPLOSION := "res://addons/pyrolux_fx/presets/3d/explosion_grenade.tscn"
const FIRE := "res://Vefects/Free Fire VFX/Particles/VFX_Fire_01_Big_Smoke.tscn"
const WIND := "res://Vefects/Wind VFX/VFX/Particles/VFX_Wind_Flows_01.tscn"
const DUST := "res://Vefects/Wind VFX/VFX/Particles/VFX_Wind_Dust_Specs_01.tscn"
const BLOOD := "res://Vefects/Free Blood VFX/VFX/Particles/Once/VFX_Splat_01_Floor_Rot_Once.tscn"
const LIGHTNING := "res://Vefects/Zap VFX/VFX/Zap/Particles/VFX_Zap_02_Blue.tscn"


static func instantiate(path: String) -> Node3D:
	if not is_drawing() or not ResourceLoader.exists(path):
		return null
	var effect := (load(path) as PackedScene).instantiate() as Node3D
	# The game has no sound mix yet; see the audio design.
	for player in effect.find_children("*", "AudioStreamPlayer3D", true, false):
		player.free()
	return effect


## False without a window, where effects would only cost time.
static func is_drawing() -> bool:
	return DisplayServer.get_name() != "headless"
