class_name BuildingData
extends Resource
## One building type. Instances are generated from the GDD by tools/build_content.py: edit the stat page, not the .tres.

enum Site { LAND, COASTAL }

@export var id: StringName
@export var display_name: String
@export var asset_id: String
@export var faction: StringName

@export_group("Economy")
@export var cost_materials: int
@export var cost_aether: int
@export var work: int
@export var supply: int
@export var storage: int
@export var is_drop_off: bool

@export_group("Structure")
@export var max_health: int
@export var armor_class: StringName
## Metres (= grid cells) along x and z.
@export var footprint: Vector2i
@export var sight: int
@export var site: Site

@export_group("Tech")
## Building that must be completed first; empty for none.
@export var requires: StringName
@export var produces: Array[StringName]


func is_headquarters() -> bool:
	return requires.is_empty()


func cost() -> Dictionary:
	return {GameIds.MATERIALS: cost_materials, GameIds.AETHER: cost_aether}


func scene_path() -> String:
	return "res://content/buildings/%s.tscn" % id
