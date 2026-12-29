class_name UnitMotion
extends RefCounted
## How the model of a unit moves between two steps of the simulation: smooth positions, turns with inertia, and the lean,
## hover and swell that fit its kind. Only what is seen: the unit itself stands and shoots where the simulation says.

## Fastest turn and how fast a turn starts and ends, in degrees per second and per second squared.
const TURNS := {
	UnitData.Kind.WORKER: Vector2(480, 3600), UnitData.Kind.SOLDIER: Vector2(480, 3600),
	UnitData.Kind.VEHICLE: Vector2(170, 700), UnitData.Kind.CREATURE: Vector2(200, 900),
}
const FLIGHT_TURN := Vector2(280, 900)
## A turn slows down when this many times its angle is left per second, so that it does not swing past its end.
const TURN_SETTLE := 7.0
## Lean of a flyer in degrees: into a turn, nose down at full speed, and for each m/s² of speeding up.
const BANK := 26.0
const NOSE_DOWN := 7.0
const LEAN_PER_ACCELERATION := 0.5
## How far a hovering flyer drifts, in metres (side, height, front) and how far it rolls, in degrees.
const DRIFT := Vector3(0.16, 0.24, 0.14)
const DRIFT_ROLL := 2.2
## A ship on the swell: height in metres, roll in degrees.
const SWELL := 0.05
const SWELL_ROLL := 1.6
## A vehicle dips when it brakes and rises when it speeds up, in degrees for each m/s².
const SUSPENSION := 0.25
## A model that jumps further than this at once was moved and did not walk.
const LEAP := 6.0

var heading := 0.0
## Metres per second over the ground, without the steps of the simulation.
var speed := 0.0
## For the shader. A flyer: how hard it works its wings, 0 to 1, and where in the beat it is, in radians.
## Everything else: 0 when it stands to 1 when it walks, and the metres it walked.
var effort := 0.5
var beat := 0.0

var _unit: Node3D
var _visual: Node3D
var _data: UnitData
var _turn_rate := 0.0
var _acceleration := 0.0
var _lean := Vector2.ZERO
var _last := Vector3.INF
# Each unit has its own rhythm.
var _clock := randf() * 100.0


func _init(unit: Node3D, visual: Node3D, data: UnitData) -> void:
	_unit = unit
	_visual = visual
	_data = data
	beat = _clock
	# The unit moves in steps of the simulation, and its model in every frame.
	visual.top_level = true
	visual.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF


## Turns towards a direction on the ground; ZERO keeps the heading.
func turn_to(direction: Vector2, delta: float) -> void:
	var limit: Vector2 = FLIGHT_TURN if _data.domain == GameIds.AIR else TURNS[_data.kind]
	var wanted := 0.0
	if direction.length_squared() > 0.0001:
		wanted = angle_difference(heading, atan2(direction.x, direction.y)) * TURN_SETTLE
	var fastest := deg_to_rad(limit.x)
	_turn_rate = move_toward(_turn_rate, clampf(wanted, -fastest, fastest), deg_to_rad(limit.y) * delta)
	heading = wrapf(heading + _turn_rate * delta, -PI, PI)


## Puts the model where the unit is seen in this frame. `lift` raises it, `fall` tips it over, from 0 to 1.
func follow(delta: float, lift := 0.0, fall := 0.0) -> void:
	delta = maxf(delta, 0.0001)
	_clock += delta
	var here := _unit.get_global_transform_interpolated().origin
	if _last == Vector3.INF or _last.distance_to(here) > LEAP:
		_last = here
	var now := Vector2(here.x - _last.x, here.z - _last.z).length() / delta
	_last = here
	var before := speed
	speed = lerpf(speed, now, 1.0 - exp(-14.0 * delta))
	_acceleration = lerpf(_acceleration, (speed - before) / delta, 1.0 - exp(-6.0 * delta))

	var tilt := Vector2.ZERO  # nose down, right side down
	var offset := Vector3(0, lift, 0)
	if _data.domain == GameIds.AIR:
		var pace := clampf(speed / _data.speed, 0.0, 1.0)
		var calm := 1.0 - 0.6 * pace
		tilt.x = NOSE_DOWN * pace + clampf(_acceleration * LEAN_PER_ACCELERATION, -9.0, 9.0) + 1.3 * sin(_clock * 0.83) * calm
		tilt.y = -BANK * clampf(rad_to_deg(_turn_rate) / FLIGHT_TURN.x, -1.0, 1.0) + DRIFT_ROLL * _wave(0.61) * calm
		offset += Vector3(_wave(0.47), _wave(0.92), _wave(0.38)) * DRIFT * calm
		effort = lerpf(effort, clampf(0.55 + 0.25 * pace + _acceleration * 0.03, 0.35, 1.0), 1.0 - exp(-3.0 * delta))
		beat += delta * (4.5 + 3.5 * effort)
	elif _data.domain == GameIds.WATER:
		tilt = Vector2(0.7 * _wave(0.8) - clampf(speed / _data.speed, 0.0, 1.0) * 1.2, SWELL_ROLL * _wave(0.67))
		offset.y += SWELL * _wave(1.1)
	elif _data.kind == UnitData.Kind.VEHICLE:
		tilt.x = clampf(-_acceleration * SUSPENSION, -2.5, 2.5)
	if _data.domain == GameIds.GROUND:
		effort = lerpf(effort, clampf(speed / (0.5 * _data.speed), 0.0, 1.0), 1.0 - exp(-8.0 * delta))
		beat = fmod(beat + now * delta, 10000.0)
	_lean = _lean.lerp(tilt, 1.0 - exp(-5.0 * delta))
	var turned := Basis(Vector3.UP, heading)
	var leaning := Basis.from_euler(Vector3(deg_to_rad(_lean.x) - fall * PI / 2.0, 0.0, deg_to_rad(_lean.y)))
	_visual.global_transform = Transform3D(turned * leaning, here + turned * offset)


# From -1 to 1, without a rhythm that the eye could catch.
func _wave(pace: float) -> float:
	return 0.65 * sin(_clock * pace * 1.7) + 0.35 * sin(_clock * pace * 2.9 + 1.3)
