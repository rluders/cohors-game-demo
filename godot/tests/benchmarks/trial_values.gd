class_name TrialValues
extends RefCounted
## Changes stats for one run of a benchmark, to try a value before it goes into the GDD: arguments such as
## `warrior.max_health=200 warehouse.cost_materials=150 rules.cover_damage_percent=70`.


## Applies them to the loaded content; returns the other arguments.
static func apply() -> PackedStringArray:
	var others := PackedStringArray()
	var catalog := ContentCatalog.load_default()
	for argument in OS.get_cmdline_user_args():
		if not argument.contains("=") or argument.begins_with("second.") or AiLevel.NAMES.has(StringName(argument.get_slice(".", 0))):
			others.append(argument)
			continue
		var target := argument.get_slice("=", 0)
		var id := StringName(target.get_slice(".", 0))
		var data: Resource = catalog.rules if id == &"rules" else catalog.unit(id) if catalog.unit(id) != null else catalog.building(id)
		var property := target.get_slice(".", 1)
		assert(data != null and property in data, "unknown value %s" % target)
		data.set(property, type_convert(argument.get_slice("=", 1), typeof(data.get(property))))
		_changed.append(data)
	return others


# Keeps the changed resources loaded: the next match would read them from disk again.
static var _changed: Array[Resource] = []
