extends Control


func _ready() -> void:
	theme = UiTheme.of(&"")
	%Picture.texture = VisualRegistry.picture("menu")
	# Each faction's button wears its own frame.
	%Dominion.theme = UiTheme.of(GameIds.DOMINION)
	%Clans.theme = UiTheme.of(GameIds.CLANS)
	%Dominion.pressed.connect(GameSession.start_match.bind(GameIds.DOMINION))
	%Clans.pressed.connect(GameSession.start_match.bind(GameIds.CLANS))
	%Easier.pressed.connect(Settings.step.bind(&"opponent", -1))
	%Harder.pressed.connect(Settings.step.bind(&"opponent", 1))
	Settings.changed.connect(_show_opponent)
	_show_opponent()
	%Settings.pressed.connect(func() -> void: add_child(SettingsPanel.new()))
	%Quit.pressed.connect(get_tree().quit)
	%Dominion.grab_focus()


func _show_opponent() -> void:
	var levels: Array = Settings.CHOICES[&"opponent"]
	var level: StringName = Settings.value(&"opponent")
	%Opponent.text = "Opponent: %s" % AiLevel.NAMES[level]
	%Easier.disabled = level == levels[0]
	%Harder.disabled = level == levels[-1]
