extends SceneTree
## Moves six units along a path with turns and prints how smooth it looks: speed, heading, clips.
## From godot/: godot --fixed-fps 60 --screen 0 --windowed --resolution 1280x720 --path . --script ../.claude/skills/cohors-asset-look/scripts/motion.gd
## Good: the highest speed is the speed of the unit data, "change per frame" stays below 0.2, a soldier changes clips
## twelve times (three walks), and no turn is faster than UnitMotion allows.
func _initialize() -> void:
	_go.call_deferred()
func _go() -> void:
	var session: Node = root.get_node("GameSession")
	session.ai_enabled = false
	var game: Node = load(session.MATCH_SCENE).instantiate()
	root.add_child(game)
	game.fog.visible = false
	var world = game.world
	var at: Vector2 = world.map.starts[0] + Vector2(18, 14)
	var units := []
	var ids := [&"infantry", &"heavy_tank", &"interceptor", &"warrior", &"annihilator", &"storm_roc"]
	for i in ids.size():
		units.append(world.spawn_unit(world.catalog.unit(ids[i]), 0, at + Vector2(0, (i - 2.5) * 5.0)))
	for i in 20: await process_frame
	var log := {}
	for u in units: log[u] = []
	var legs := [Vector2(9, 0), Vector2(9, -9), Vector2(0, -9)]
	var origin := {}
	for u in units: origin[u] = u.ground()
	var clock := 0.0
	var leg := -1
	while clock < 9.0:
		if int(clock / 2.5) != leg and int(clock / 2.5) < legs.size():
			leg = int(clock / 2.5)
			for u in units: u.go_to(origin[u] + legs[leg])
		await process_frame
		var delta := 1.0 / 60.0
		clock += delta
		for u in units:
			log[u].append([delta, u._visual.global_position, u._visual.global_rotation.y, str(u._animator.current()) if u._animator else "-", u._animator._player.speed_scale if u._animator else 0.0])
	for u in units:
		var a: Array = log[u]
		var speeds := []; var turns := []; var still := 0; var moving := 0; var off := 0.0; var changes := 0; var clips := {}
		for i in range(1, a.size()):
			var d: Vector3 = a[i][1] - a[i - 1][1]
			var v: float = Vector2(d.x, d.z).length() / a[i][0]
			speeds.append(v)
			turns.append(absf(rad_to_deg(angle_difference(a[i - 1][2], a[i][2]))) / a[i][0])
			if a[i][3] != a[i - 1][3]: changes += 1
			clips[a[i][3]] = snappedf(clips.get(a[i][3], 0.0) + a[i][0], 0.01)
			if v > 0.5:
				moving += 1
				off += absf(rad_to_deg(angle_difference(atan2(d.x, d.z), a[i][2])))
		var jerk := 0.0
		for i in range(1, speeds.size()): jerk += absf(speeds[i] - speeds[i - 1])
		speeds.sort(); turns.sort()
		print("%-12s frames %d  speed median %.2f max %.2f  change per frame %.3f  turn max %.0f deg/s p95 %.0f  mean angle off %.0f  clip changes %d %s" % [u.data.id, a.size(), speeds[speeds.size() / 2], speeds[-1], jerk / speeds.size(), turns[-1], turns[int(turns.size() * 0.95)], off / maxi(1, moving), changes, clips])
	for u in units:
		if u._animator: print("frames pace ", u.data.id, u._animator._pace)
	quit()
