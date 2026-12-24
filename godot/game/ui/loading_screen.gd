extends Control
## Loads the match scene and every model and picture it shows before the match starts, so that nothing stutters
## when it first appears.

const TIPS: Array[String] = [
	"Workers gather, build and repair. Never leave one idle.",
	"Units on the Rift Site earn Aether. Holding it takes more than one.",
	"Running out of supply stops production. Raise it before you need it.",
	"Hold A and right-click to attack everything on the way.",
	"Ridges block sight and shots. Fight around them.",
]

var _paths := PackedStringArray()

@onready var _bar: ProgressBar = %Progress


func _ready() -> void:
	theme = UiTheme.of(GameSession.player_faction)
	%Picture.texture = VisualRegistry.picture("loading")
	%Title.text = GameIds.FACTION_NAMES[GameSession.player_faction]
	%Tip.text = TIPS.pick_random()
	_paths = VisualRegistry.preload_paths(ContentCatalog.load_default())
	_paths.append(GameSession.MATCH_SCENE)
	for path in _paths:
		ResourceLoader.load_threaded_request(path)


func _process(_delta: float) -> void:
	var done := 0
	for path in _paths:
		if ResourceLoader.load_threaded_get_status(path) != ResourceLoader.THREAD_LOAD_IN_PROGRESS:
			done += 1
	_bar.value = float(done) / _paths.size()
	if done == _paths.size():
		set_process(false)
		# Held by the session: a resource that nobody holds is loaded again.
		GameSession.keep_loaded(_paths)
		get_tree().change_scene_to_file(GameSession.MATCH_SCENE)
