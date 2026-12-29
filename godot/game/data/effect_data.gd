class_name EffectData
extends Resource
## One status effect. Generated from the GDD by tools/build_content.py: edit the page, not the .tres.

@export var id: StringName
@export var display_name: String
## Factor on the unit's speed.
@export var speed: float
## Factor on the time between two attacks; below 1 is faster.
@export var attack_cooldown: float
## Factor on the damage of `damage_taken_type` that the unit takes.
@export var damage_taken: float
@export var damage_taken_type: StringName


func is_boost() -> bool:
	return speed > 1.0 and attack_cooldown <= 1.0
