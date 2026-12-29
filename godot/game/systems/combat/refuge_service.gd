class_name RefugeService
extends RefCounted
## Where somebody can be treated without being shot (GDD: Downed soldiers): out of reach of every enemy the team sees,
## behind a ridge, or behind a low wall.

## An enemy counts from this far beyond its range, because it will come closer.
const MARGIN := 2.0
const STEP := 2.0
const DIRECTIONS := 16
## A place behind a wall is good enough when at most this share of a soldier can be hit there.
const SHELTERED := 0.5
const LINE_CLEAR := 0
## Soldiers fire for comrades who help somebody within this distance.
const HELPERS_NEAR := 12.0

var _world: MatchWorld


func _init(world: MatchWorld) -> void:
	_world = world


## The nearest place within `reach` where fewer enemies can hit `healer` than at `from`, with none at all if there is one.
## `from` itself when nobody can hit it there; Vector2.INF when nowhere is better.
## `shooter`: an enemy that counts although the team may not see it, because it has just hit somebody.
func find(healer: GameUnit, from: Vector2, reach: float, shooter: GameUnit = null) -> Vector2:
	var enemies := _enemies_near(healer, from, reach)
	if shooter != null and not enemies.has(shooter):
		enemies.append(shooter)
	var fewest := _count(enemies, from, healer)
	if fewest == 0:
		return from
	var best := Vector2.INF
	var distance := STEP
	while distance <= reach:
		for i in DIRECTIONS:
			# The middle of a cell: a walk may end a little short, and beside the shelter would be in the open.
			var place := (from + Vector2.from_angle(TAU * i / DIRECTIONS) * distance).floor() + Vector2(0.5, 0.5)
			if not _world.navigation.fits(GameIds.GROUND, place, healer.data.radius):
				continue
			var count := _count(enemies, place, healer)
			if count < fewest:
				fewest = count
				best = place
		if fewest == 0:
			break
		distance += STEP
	return best


## The enemy in range of `soldier` that can hit a comrade who drags or treats somebody near it; null without one.
func threat_to_helpers(soldier: GameUnit) -> GameUnit:
	for fallen in _world.fallen:
		if fallen.team != soldier.team or fallen.ground().distance_to(soldier.ground()) > HELPERS_NEAR:
			continue
		var helper := _helper_of(fallen)
		if helper == null or helper == soldier:
			continue
		var best: GameUnit
		for enemy in _enemies_near(helper, helper.ground(), 0.0):
			if TargetLayers.accepts(soldier.data.target_layers, enemy.get_target_layer()) and soldier.weapon.target_in_range(enemy) \
					and _can_hit(enemy, helper.ground(), helper) and (best == null or enemy.ground().distance_to(helper.ground()) < best.ground().distance_to(helper.ground())):
				best = enemy
		if best != null:
			return best
	return null


## Where somebody runs who has lost their nerve: the safest place within `reach`, or simply away from the enemies.
func flight_from(unit: GameUnit, reach: float) -> Vector2:
	var refuge := find(unit, unit.ground(), reach)
	if refuge != Vector2.INF and refuge != unit.ground():
		return refuge
	var away := Vector2.ZERO
	for enemy in _enemies_near(unit, unit.ground(), reach):
		away += enemy.ground().direction_to(unit.ground())
	if away.is_zero_approx():
		var home := _world.headquarters_of(unit.team)
		away = unit.ground().direction_to(home.footprint().get_center()) if home != null else Vector2.ZERO
	return unit.ground() + away.normalized() * reach


func _helper_of(fallen: GameUnit) -> GameUnit:
	var rescuer := fallen.downed.get_rescuer()
	if EntityId.is_valid(rescuer):
		return _world.registry.resolve(rescuer) as GameUnit
	for unit in _world.units:
		if unit.drags == fallen:
			return unit
	return null


func _enemies_near(healer: GameUnit, from: Vector2, reach: float) -> Array[GameUnit]:
	return _world.units.filter(func(unit: GameUnit) -> bool:
		return unit.team != healer.team and unit.data.can_hit(GameIds.GROUND) and not unit.data.is_worker() \
				and unit.ground().distance_to(from) <= unit.data.attack_range + MARGIN + reach and _world.is_visible_to(healer.team, unit))


func _count(enemies: Array[GameUnit], place: Vector2, healer: GameUnit) -> int:
	return enemies.filter(func(enemy: GameUnit) -> bool: return _can_hit(enemy, place, healer)).size()


func _can_hit(enemy: GameUnit, place: Vector2, healer: GameUnit) -> bool:
	if enemy.ground().distance_to(place) > enemy.data.attack_range + MARGIN:
		return false
	if enemy.data.fire_policy != UnitData.FirePolicy.DIRECT:
		return true
	var line := _world.navigation.line_of_fire.query_batch([enemy.global_position], [Vector3(place.x, healer.global_position.y, place.y)])
	return line[0] == LINE_CLEAR and not (enemy.data.is_stopped_by_cover() and _world.cover.exposure_at(enemy, place, healer) <= SHELTERED)
