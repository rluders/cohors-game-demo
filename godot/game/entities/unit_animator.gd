class_name UnitAnimator
extends Node
## Plays the clips of a unit's model: idle, move, run, attack, hit, death and, for a healer, heal (docs: Asset integration). It only shows
## what the unit does and never changes it. A model without an AnimationPlayer has no animator, and each missing clip
## is left out.

## Whoever goes down lies on the ground after this long, before a comrade can take hold of them.
const FALL_SECONDS := 1.4
const BLEND := 0.15
const LOOPS: Array[StringName] = [&"idle", &"move", &"run", &"heal"]
## Below this speed in metres per second the unit stands.
const MOVE_SPEED := 0.3
## Speed at which the feet do not slide, in metres per second, for clips where it cannot be measured.
const CLIP_SPEED := {&"move": 2.2, &"run": 5.0}
## How much faster or slower than recorded a step may be played.
const PACE := Vector2(0.6, 1.7)
## Between two gaits a unit keeps the one it has, within this share of the speed where they meet.
const GAIT_MARGIN := 0.12
## A jolt may not interrupt an attack, and not repeat for every bullet.
const HIT_PAUSE := 1.2
## Health is given twice per second: the clip goes on this long after the last time.
const HEAL_SECONDS := 0.8

var _player: AnimationPlayer
var _weapon: AttackComponent
var _speed := 0.0
var _pace := CLIP_SPEED
var _runs := false
var _direction := 1.0
var _is_down := false
## An attack or a hit that plays to its end; empty for none.
var _once := &""
var _hit_wait := 0.0
var _heal_left := 0.0


## Returns null when the model has no clips.
static func attach(visual: Node3D, weapon: AttackComponent, health: DamageableComponent, asset_id := "") -> UnitAnimator:
	var players := visual.find_children("*", "AnimationPlayer", true, false)
	if players.is_empty():
		return null
	var animator := UnitAnimator.new()
	animator._player = players[0]
	animator._weapon = weapon
	animator._pace = StepLength.speeds(visual, animator._player, asset_id, CLIP_SPEED)
	for clip in LOOPS:
		if animator._player.has_animation(clip):
			animator._player.get_animation(clip).loop_mode = Animation.LOOP_LINEAR
	animator._player.animation_finished.connect(animator._on_finished)
	weapon.attack_performed.connect(func(_target: Node, _applied: int) -> void: animator.show_attack())
	health.on_damage.connect(func(_amount: int) -> void: animator.show_hit())
	visual.add_child(animator)
	return animator


## `backwards`: it walks away from what it looks at.
func set_speed(speed: float, backwards := false) -> void:
	_speed = speed
	_direction = -1.0 if backwards else 1.0


func set_down(value: bool) -> void:
	_is_down = value
	_once = &""
	if value and _player.has_animation(&"death"):
		_play(&"death", maxf(1.0, _player.get_animation(&"death").length / FALL_SECONDS))


func show_attack() -> void:
	# An attack that takes longer than the pause between two attacks is played faster, so that each one is seen whole.
	if _player.has_animation(&"attack"):
		_play_once(&"attack", maxf(1.0, _player.get_animation(&"attack").length / maxf(_weapon.cooldown, 0.1)))


func show_hit() -> void:
	if _once == &"" and _hit_wait <= 0.0:
		_hit_wait = HIT_PAUSE
		_play_once(&"hit")


func show_heal() -> void:
	_heal_left = HEAL_SECONDS


func current() -> StringName:
	return StringName(_player.current_animation)


func _process(delta: float) -> void:
	_hit_wait -= delta
	_heal_left -= delta
	if _is_down or (_once != &"" and _speed < MOVE_SPEED):
		return
	_once = &""
	var clip := &"heal" if _heal_left > 0.0 and _player.has_animation(&"heal") else &"idle"
	if _speed > MOVE_SPEED:
		var meet := sqrt(_pace[&"move"] * _pace[&"run"])
		_runs = _speed > meet * (1.0 - GAIT_MARGIN if _runs else 1.0 + GAIT_MARGIN)
		clip = &"run" if _runs and _player.has_animation(&"run") else &"move"
	_play(clip, clampf(_speed / _pace[clip], PACE.x, PACE.y) * _direction if _pace.has(clip) else 1.0)


func _play_once(clip: StringName, speed := 1.0) -> void:
	if not _is_down and _player.has_animation(clip):
		_once = clip
		_player.stop(true)
		_player.play(clip, BLEND)
		_player.speed_scale = speed


func _play(clip: StringName, speed := 1.0) -> void:
	if _player.has_animation(clip):
		_player.play(clip, BLEND)
		_player.speed_scale = speed


func _on_finished(clip: StringName) -> void:
	if clip == _once:
		_once = &""
