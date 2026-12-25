class_name AbilityData
extends Resource
## One active ability. Generated from the GDD by tools/build_content.py: edit the page, not the .tres.

## What the player points at. UNIT and VEHICLE are visible enemies that the weapon of the unit could hit.
enum Target { SELF, UNIT, VEHICLE, POINT }

@export var id: StringName
@export var display_name: String
## The unit type that has it.
@export var unit: StringName
@export var cost_aether: int
## Seconds.
@export var cooldown: float

@export_group("Target")
@export var target: Target
@export var range: float
@export var needs_line: bool
## Everything hostile within this many metres of the point is hit; 0 for the target alone.
@export var radius: float

@export_group("Effect")
## Id of the EffectData it causes, for `effect_seconds`; empty for none.
@export var effect: StringName
@export var effect_seconds: float
## Id of the EffectData that follows, for `aftermath_seconds`; empty for none.
@export var aftermath: StringName
@export var aftermath_seconds: float
@export var unit_damage: int
@export var unit_damage_type: StringName
@export var building_damage: int
@export var building_damage_type: StringName
## How long the target stays visible to the team of the caster.
@export var reveal_seconds: float
