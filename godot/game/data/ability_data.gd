class_name AbilityData
extends Resource
## One active ability. Generated from the GDD by tools/build_content.py: edit the page, not the .tres.

@export var id: StringName
@export var display_name: String
## The unit type that has it.
@export var unit: StringName
@export var cost_aether: int
## Seconds.
@export var cooldown: float
## Id of the EffectData it puts on the caster, for `effect_seconds`.
@export var effect: StringName
@export var effect_seconds: float
## Id of the EffectData that follows, for `aftermath_seconds`.
@export var aftermath: StringName
@export var aftermath_seconds: float


func cost() -> Dictionary:
	return {GameIds.AETHER: cost_aether}
