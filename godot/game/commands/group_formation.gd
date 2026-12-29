class_name GroupFormation
extends RefCounted
## Where each unit of a group goes (GDD: Groups). Cohors lays out the slots of one row and assigns them; which units
## form which row, and where the rows lie, is decided here.

enum Shape { LINE, COLUMN, WEDGE, RING }

const NAMES := {Shape.LINE: "Line", Shape.COLUMN: "Column", Shape.WEDGE: "Wedge", Shape.RING: "Ring"}
const ICONS := {Shape.LINE: &"formation_line", Shape.COLUMN: &"formation_column", Shape.WEDGE: &"formation_wedge", Shape.RING: &"formation_ring"}
const LINE_WIDTH := 8
const COLUMN_WIDTH := 2
## Centre to centre in a row: at least this, and more for large units, in radii of the largest.
const SPACING := 1.8
const SPACING_RADII := 2.6
## A light unit that shoots at least this far stands behind the others.
const LONG_RANGE := 9.0

## Above this radius a unit is large. Large ones have a row of their own, so that they do not spread the soldiers.
const LARGE := 1.0

enum Row { LARGE, FRONT, MIDDLE, REAR }


## The place of each unit by its ID, around `point` on the plane. `facing`: null looks from the group to the point.
static func places(units: Array[GameUnit], shape: Shape, point: Vector2, world: EntityRegistryView, facing: Variant = null) -> Dictionary:
	var found := {}
	if units.is_empty():
		return found
	var ahead := _facing(units, point, facing)
	var rows := _rows(units, shape)
	var depths := rows.map(func(row: Array[GameUnit]) -> float: return _depth(_layout(row, shape, row == rows[0]), row))
	var total: float = depths.reduce(func(sum: float, depth: float) -> float: return sum + depth, 0.0)
	var front := total / 2.0
	for i in rows.size():
		var row: Array[GameUnit] = rows[i]
		# Those in the middle of a ring stand where its centre is.
		var ahead_by: float = 0.0 if shape == Shape.RING else front - depths[i] / 2.0
		front -= depths[i]
		var centre := point + ahead * ahead_by
		var ids: Array[int] = []
		ids.assign(row.map(func(unit: GameUnit) -> int: return unit.entity_id))
		var targets := FormationAssignment.assign(_layout(row, shape, i == 0), ids, world, Vector3(centre.x, 0, centre.y), ahead)
		for id: int in targets:
			found[id] = Vector2(targets[id].x, targets[id].z)
	return found


## The speed at which all of `units` can stay together.
static func pace_of(units: Array[GameUnit]) -> float:
	return units.reduce(func(slowest: float, unit: GameUnit) -> float: return minf(slowest, unit.data.speed), INF)


static func row_of(unit: GameUnit) -> Row:
	if unit.data.is_healer() or unit.data.is_worker():
		return Row.REAR
	if unit.data.radius > LARGE:
		return Row.LARGE
	return Row.MIDDLE if unit.data.attack_range >= LONG_RANGE else Row.FRONT


static func _facing(units: Array[GameUnit], point: Vector2, facing: Variant) -> Vector2:
	var ahead := Vector2.ZERO
	if facing is Vector2:
		ahead = facing
	elif facing is Vector3:
		ahead = Vector2(facing.x, facing.z)
	if ahead.is_zero_approx():
		# In the order of the IDs, so that rounding does not depend on the order of the selection.
		var sorted := units.duplicate()
		sorted.sort_custom(func(a: GameUnit, b: GameUnit) -> bool: return a.entity_id < b.entity_id)
		ahead = point - sorted.reduce(func(sum: Vector2, unit: GameUnit) -> Vector2: return sum + unit.ground(), Vector2.ZERO) / units.size()
	return Vector2.UP if ahead.is_zero_approx() else ahead.normalized()


# The rows that have somebody, front to rear. A ring has two: those around, and those they protect.
static func _rows(units: Array[GameUnit], shape: Shape) -> Array:
	var rows := Row.keys().map(func(_name: String) -> Array[GameUnit]: return [] as Array[GameUnit])
	for unit in units:
		var row := row_of(unit)
		rows[Row.FRONT if shape == Shape.RING and row != Row.REAR else row].append(unit)
	return rows.filter(func(row: Array[GameUnit]) -> bool: return not row.is_empty())


static func _layout(row: Array[GameUnit], shape: Shape, is_first: bool) -> FormationLayout:
	var layout := FormationLayout.new()
	var largest: float = row.reduce(func(radius: float, unit: GameUnit) -> float: return maxf(radius, unit.data.radius), 0.0)
	layout.spacing = maxf(SPACING, largest * SPACING_RADII)
	layout.max_slots = maxi(1, row.size())
	if shape == Shape.WEDGE and is_first:
		layout.kind = FormationLayout.Kind.WEDGE
	elif shape == Shape.RING and is_first and row.size() > 2:
		layout.kind = FormationLayout.Kind.CIRCLE
	else:
		layout.kind = FormationLayout.Kind.GRID
		layout.ranks = ceili(float(row.size()) / (COLUMN_WIDTH if shape == Shape.COLUMN else LINE_WIDTH))
	return layout


static func _depth(layout: FormationLayout, row: Array[GameUnit]) -> float:
	var slots := layout.get_slots_2d(row.size())
	var box := Rect2(slots[0], Vector2.ZERO)
	for slot in slots:
		box = box.expand(slot)
	return box.size.y + layout.spacing
