extends Node
## Autoload. Carries the player's choices between scenes; a match never outlives its scene.

const MATCH_SCENE := "res://game/core/match.tscn"
const LOADING_SCENE := "res://game/ui/loading_screen.tscn"
const MENU_SCENE := "res://game/ui/main_menu.tscn"

var player_faction: StringName = GameIds.DOMINION
var map_path := "res://content/maps/rift_basin.tres"
var ai_enabled := true

var _loaded: Array[Resource] = []


func _ready() -> void:
	MatchCursor.use(&"default")


func start_match(faction: StringName) -> void:
	player_faction = faction
	get_tree().paused = false
	get_tree().change_scene_to_file(LOADING_SCENE)


## Takes over resources that were loaded with a threaded request, for the rest of the session.
func keep_loaded(paths: PackedStringArray) -> void:
	_loaded.clear()
	for path in paths:
		_loaded.append(ResourceLoader.load_threaded_get(path))


func return_to_menu() -> void:
	get_tree().paused = false
	get_tree().change_scene_to_file(MENU_SCENE)


## The faction of each team, by team id.
func factions() -> Dictionary:
	var other := GameIds.CLANS if player_faction == GameIds.DOMINION else GameIds.DOMINION
	return {GameIds.PLAYER: player_faction, GameIds.ENEMY: other}
