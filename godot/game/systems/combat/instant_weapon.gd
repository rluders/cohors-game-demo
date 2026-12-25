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
	var applied := combat.strike(owner as GameUnit, target as BaseEntity)
	attack_performed.emit(target, applied)
	return applied
