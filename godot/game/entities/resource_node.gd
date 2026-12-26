class_name ResourceNode
extends BaseEntity
## A finite deposit. The amount lives in the match's EconomyModule, keyed by this entity's id.

var type: StringName


static func create(resource_type: StringName, center: Vector2) -> ResourceNode:
	var node := ResourceNode.new()
	node.type = resource_type
	node.team = GameIds.NEUTRAL
	node.sight_range = 0
	node.position = Vector3(center.x, 0, center.y)
	node.add_child(VisualRegistry.resource_node(resource_type))
	var shape := BoxShape3D.new()
	shape.size = Vector3(BattlefieldMap.NODE_SIZE, 2, BattlefieldMap.NODE_SIZE)
	EntityParts.add_pick_body(node, shape, 2, GameIds.LAYER_RESOURCES)
	return node


func ground() -> Vector2:
	return Vector2(global_position.x, global_position.z)


func footprint() -> Rect2:
	return Rect2(BattlefieldMap.node_rect(ground()))
