class_name InstantWeapon
extends AttackComponent
## A weapon that hits in the tick of the shot. Its damage goes through CombatService like that of projectiles, so that
## cover counts.

var combat: CombatService


func try_attack(target: Node) -> int:
	var reason := check_target(target)
	if not reason.is_empty():
		_fail(reason, target)
		return 0
	_bridge.start()
	var shooter := owner as GameUnit
	# Read before the damage, which may remove the target.
	var impact: Vector3 = target.global_position
	var target_id: int = target.entity_id
	var applied := combat.strike(shooter, target as BaseEntity)
	if suppression > 0.0:
		suppression_field.report_shot(shooter.entity_id, shooter.team, target_id, impact, suppression, suppression_radius)
	attack_performed.emit(target, applied)
	return applied
