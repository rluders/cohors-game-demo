class_name UnitData
extends Resource
## One unit type. Instances are generated from the GDD by tools/build_content.py: edit the stat page, not the .tres.

enum Kind { WORKER, SOLDIER, VEHICLE, CREATURE }
enum Delivery { INSTANT, TRAVELLING, ARCING }
enum FirePolicy { DIRECT, CONTACT, INDIRECT }

@export var id: StringName
@export var display_name: String
@export var asset_id: String
@export var faction: StringName
@export var kind: Kind
## MovementDomain id: ground, water or air.
@export var domain: StringName

@export_group("Economy")
@export var cost_materials: int
@export var cost_aether: int
@export var production_seconds: float
@export var supply: int

@export_group("Body")
@export var max_health: int
@export var armor_class: StringName
@export var sight: int
@export var speed: float
@export var acceleration: float
@export var radius: float
@export var height: float
@export var altitude: float

@export_group("Weapon")
@export var weapon_name: String
@export var damage_type: StringName
@export var damage: int
## Cohors TargetLayers mask.
@export var target_layers: int
@export var attack_range: float
@export var cooldown: float
@export var delivery: Delivery
@export var projectile_speed: float
@export var blast_radius: float
@export var fire_policy: FirePolicy
@export var acquisition_radius: float
@export var leash: float
## Suppression each shot adds to the target and to those near it, in percent.
@export var suppression: int

@export_group("Healing")
## Health it gives to a comrade on foot; 0 for everyone but the healers.
@export var heal_per_second: int
@export var heal_range: float
## How far it goes by itself to help.
@export var heal_search_radius: float

@export_group("Morale")
## Share of the suppression that the unit shrugs off, in percent; 100 is never under fire.
@export var suppression_resistance: int


func is_worker() -> bool:
	return kind == Kind.WORKER


## Whether its weapon can hit units that move in `other`: ground, water or air.
func can_hit(other: StringName) -> bool:
	return TargetLayers.accepts(target_layers, TargetLayers.from_domain(other))


func is_on_foot() -> bool:
	return kind in [Kind.WORKER, Kind.SOLDIER]


## Only people on foot are low enough for the walls.
func takes_cover() -> bool:
	return is_on_foot()


## Direct shots are; blasts, indirect fire and blows are not.
func is_stopped_by_cover() -> bool:
	return fire_policy == FirePolicy.DIRECT and blast_radius == 0.0


func is_healer() -> bool:
	return heal_per_second > 0


func is_repairable() -> bool:
	return kind == Kind.VEHICLE


func cost() -> Dictionary:
	return {GameIds.MATERIALS: cost_materials, GameIds.AETHER: cost_aether}


func scene_path() -> String:
	return "res://content/units/%s.tscn" % id
