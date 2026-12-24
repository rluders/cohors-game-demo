class_name OrderValidator
extends CommandValidator
## Player orders may only name targets the player can see.

var world: MatchWorld


func validate(command: Command, view: EntityRegistryView) -> String:
	var problem := super(command, view)
	if problem.is_empty() and EntityId.is_valid(command.target_id):
		var target := view.resolve(command.target_id) as BaseEntity
		if target.team != GameIds.NEUTRAL and not world.is_visible_to(command.team, target):
			return REASON_TARGET_MISSING
	return problem
