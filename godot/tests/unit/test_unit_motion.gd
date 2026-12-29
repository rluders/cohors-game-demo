extends GdUnitTestSuite
## How a model turns, leans and hovers. Steps the motion by hand, so no frame rate matters.

const STEP := 1.0 / 60.0

var _unit: Node3D
var _visual: Node3D


func before_test() -> void:
	_unit = auto_free(Node3D.new())
	_visual = Node3D.new()
	_unit.add_child(_visual)
	add_child(_unit)


func _motion_of(kind: UnitData.Kind, domain: StringName) -> UnitMotion:
	var data := UnitData.new()
	data.kind = kind
	data.domain = domain
	data.speed = 10.0
	return UnitMotion.new(_unit, _visual, data)


func test_a_turn_starts_gently_and_ends_at_the_direction_without_swinging_past() -> void:
	var motion := _motion_of(UnitData.Kind.VEHICLE, GameIds.GROUND)
	motion.turn_to(Vector2.RIGHT, STEP)
	assert_float(rad_to_deg(motion.heading)).is_less(1.0)
	var furthest := 0.0
	for i in 180:
		motion.turn_to(Vector2.RIGHT, STEP)
		furthest = maxf(furthest, motion.heading)
	assert_float(rad_to_deg(motion.heading)).is_equal_approx(90.0, 1.0)
	assert_float(rad_to_deg(furthest)).is_less(93.0)


func test_a_flyer_never_hangs_still_and_a_soldier_does() -> void:
	for case: Array in [[UnitData.Kind.CREATURE, GameIds.AIR, true], [UnitData.Kind.SOLDIER, GameIds.GROUND, false]]:
		var motion := _motion_of(case[0], case[1])
		var low := INF
		var high := -INF
		for i in 600:
			motion.follow(STEP)
			low = minf(low, _visual.global_position.y)
			high = maxf(high, _visual.global_position.y)
		assert_bool(high - low > 0.1).is_equal(case[2])
		assert_float(high - low).is_less(1.0)


func test_a_flyer_leans_into_its_turn() -> void:
	var motion := _motion_of(UnitData.Kind.VEHICLE, GameIds.AIR)
	for i in 15:
		motion.turn_to(Vector2.RIGHT, STEP)
		motion.follow(STEP)
	# It turns to its left, which is +X for a model that looks along +Z: that wing goes down.
	assert_float(_visual.global_basis.x.y).is_less(-0.1)
