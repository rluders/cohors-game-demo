class_name BattlefieldMap
extends Resource
## Authored layout of a battlefield, in metres (1 cell = 1 m, origin at the north-west corner, x east, y = z south).
## It is the single source for navigation, placement, line of fire, vision and the greybox geometry.

@export var id: StringName
@export var display_name: String
@export var size: Vector2i
## Navigable water. Everything else is land.
@export var water: Array[Rect2i]
## Impassable, opaque terrain.
@export var ridges: Array[Rect2i]
@export var ridge_height: float = 4.0
## One cell thick: ground units go around them, everyone sees and shoots over them (GDD: Cover).
@export var low_walls: Array[Rect2i]
@export var low_wall_height: float = 1.2
## Headquarters centre of each team, by team id.
@export var starts: PackedVector2Array
@export var materials_nodes: PackedVector2Array
@export var aether_nodes: PackedVector2Array
@export var rift_site: Vector2
## Where coastal buildings may stand. Each pad touches water on exactly one side.
@export var coastal_pads: Array[Rect2i]

## Resource nodes and the Rift structure cover this many cells per side.
const NODE_SIZE := 2


func bounds() -> Rect2:
	return Rect2(Vector2.ZERO, size)


func contains(cell: Vector2i) -> bool:
	return Rect2i(Vector2i.ZERO, size).has_point(cell)


func is_water(cell: Vector2i) -> bool:
	return water.any(func(area: Rect2i) -> bool: return area.has_point(cell))


func is_ridge(cell: Vector2i) -> bool:
	return ridges.any(func(area: Rect2i) -> bool: return area.has_point(cell))


## The cells a node (or the Rift structure) at `center` covers.
static func node_rect(center: Vector2) -> Rect2i:
	return Rect2i(Vector2i(center) - Vector2i.ONE * (NODE_SIZE / 2), Vector2i.ONE * NODE_SIZE)
