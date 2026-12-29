class_name UnitOrder
extends RefCounted
## One thing a unit was told to do. `target` may be freed while the order runs; check it before use.

enum Type { MOVE, ATTACK_MOVE, ATTACK, HOLD, GATHER, BUILD, REPAIR, ABILITY, RESCUE, HEAL }

var type: Type
var point: Vector2
var target: Node3D
## The speed of the group it walks with; 0 when it walks alone.
var pace := 0.0


static func to_point(order_type: Type, at: Vector2) -> UnitOrder:
	var order := UnitOrder.new()
	order.type = order_type
	order.point = at
	return order


static func on_target(order_type: Type, entity: Node3D) -> UnitOrder:
	var order := to_point(order_type, Vector2(entity.global_position.x, entity.global_position.z))
	order.target = entity
	return order


## Uses the ability of the unit on `entity`, or on the ground when it is null.
static func ability(entity: Node3D, at: Vector2) -> UnitOrder:
	var order := to_point(Type.ABILITY, at)
	order.target = entity
	return order


static func hold() -> UnitOrder:
	return to_point(Type.HOLD, Vector2.ZERO)


func target_exists() -> bool:
	return is_instance_valid(target) and target.is_inside_tree() and not target.is_queued_for_deletion()
