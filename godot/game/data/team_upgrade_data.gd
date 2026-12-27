class_name TeamUpgradeData
extends Resource
## One permanent upgrade. Generated from the GDD by tools/build_content.py: edit the page, not the .tres.

@export var id: StringName
@export var display_name: String
@export var faction: StringName
## The building type that researches it.
@export var building: StringName
@export var cost_materials: int
@export var cost_aether: int
@export var seconds: float
## What it multiplies: {"unit": UnitData id, or empty for the whole team; "value": one of UpgradeService.VALUES;
## "factor": float}.
@export var changes: Array[Dictionary]


func cost() -> Dictionary:
	return {GameIds.MATERIALS: cost_materials, GameIds.AETHER: cost_aether}
