class_name RulesData
extends Resource
## Match rules that are not tied to one unit or building. Generated from the "game data" rule tables of the
## GDD by tools/build_content.py; every property is a `Key` of one of those tables.

@export_group("Economy")
@export var start_materials: int
@export var start_aether: int
@export var start_workers: int
@export var worker_capacity: int
@export var worker_harvest_amount: int
@export var worker_harvest_seconds: float
@export var interaction_range: float
@export var materials_node_amount: int
@export var aether_node_amount: int
@export var supply_cap: int

@export_group("Construction")
@export var builder_work_per_second: int
@export var max_builders: int
@export var site_start_health_percent: int
@export var construction_refund_percent: int
@export var placement_clearance: int
@export var node_clearance: int
@export var repair_health_per_second: int
@export var repair_health_per_material: int
@export var repair_search_radius: float

@export_group("Fear")
@export var fear_of_wounds: int
@export var fear_of_loss: int
@export var fear_of_fire: int
@export var fear_radius: float
@export var courage_per_comrade: int
@export var courage_most: int
@export var shaken_enter: int
@export var shaken_exit: int
@export var panic_enter: int
@export var panic_exit: int
@export var fear_delay: float
@export var fear_recovery: int
@export var panic_reach: float

@export_group("Cover")
@export var cover_damage_percent: int
@export var cover_search_radius: float

@export_group("Suppression")
@export var suppression_radius: float
@export var suppression_enter: int
@export var suppression_exit: int
@export var suppression_delay: float
@export var suppression_recovery: int
@export var cover_suppression_percent: int

@export_group("Downed")
@export var downed_seconds: float
@export var rescue_seconds: float
@export var rescue_health_percent: int
@export var rescue_range: float
@export var rescue_search_radius: float
@export var drag_reach: float
@export var drag_speed_percent: int

@export_group("Memory")
@export var memory_seconds: int
@export var danger_seconds: int
@export var danger_radius: float

@export_group("Production")
@export var production_queue_size: int
@export var production_refund_percent: int
@export var production_exit_rings: int

@export_group("Rift Site")
@export var rift_radius: float
@export var rift_min_presence: int
@export var rift_capture_threshold: int
@export var rift_capture_rate: int
@export var rift_rate_per_extra_unit: int
@export var rift_max_counted_units: int
@export var rift_neutralize_rate: int
@export var rift_decay_rate: int
@export var rift_grant_amount: int
@export var rift_grant_seconds: int
