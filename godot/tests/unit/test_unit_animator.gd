extends GdUnitTestSuite
## The clip that a unit's model shows for what the unit does. Uses a made-up model, so it runs without any asset.

var _visual: Node3D
var _weapon: AttackComponent
var _health: DamageableComponent
var _animator: UnitAnimator


func before_test() -> void:
	_visual = auto_free(Node3D.new())
	_weapon = auto_free(AttackComponent.new())
	_health = auto_free(DamageableComponent.new())
	var library := AnimationLibrary.new()
	for clip: StringName in [&"idle", &"move", &"run", &"attack", &"hit", &"death", &"heal"]:
		var animation := Animation.new()
		animation.length = 0.2
		library.add_animation(clip, animation)
	var player := AnimationPlayer.new()
	player.add_animation_library(&"", library)
	_visual.add_child(player)
	add_child(_visual)
	_animator = UnitAnimator.attach(_visual, _weapon, _health)


func _settle(speed: float) -> void:
	for i in 40:
		_animator.set_speed(speed)
	await get_tree().process_frame
	await get_tree().process_frame


func test_speed_selects_the_clip() -> void:
	await _settle(0.0)
	assert_str(_animator.current()).is_equal("idle")
	await _settle(2.0)
	assert_str(_animator.current()).is_equal("move")
	await _settle(6.0)
	assert_str(_animator.current()).is_equal("run")


func test_an_attack_plays_once_and_a_hit_does_not_cut_it_short() -> void:
	await _settle(0.0)
	_weapon.attack_performed.emit(null, 5)
	_health.on_damage.emit(5)
	assert_str(_animator.current()).is_equal("attack")
	await get_tree().create_timer(0.4).timeout
	assert_str(_animator.current()).is_equal("idle")


func test_a_unit_that_is_down_stays_down_until_it_is_rescued() -> void:
	_animator.set_down(true)
	_weapon.attack_performed.emit(null, 5)
	await _settle(3.0)
	assert_str(_animator.current()).is_not_equal("move")
	_animator.set_down(false)
	await _settle(0.0)
	assert_str(_animator.current()).is_equal("idle")


func test_a_model_without_clips_has_no_animator() -> void:
	assert_object(UnitAnimator.attach(auto_free(Node3D.new()), _weapon, _health)).is_null()


func test_a_healer_shows_it_while_it_stands_and_stops_a_moment_later() -> void:
	await _settle(0.0)
	_animator.show_heal()
	await _settle(0.0)
	assert_str(_animator.current()).is_equal("heal")
	await _settle(2.0)
	assert_str(_animator.current()).is_equal("move")
	await _settle(0.0)
	await get_tree().create_timer(1.0).timeout
	assert_str(_animator.current()).is_equal("idle")
