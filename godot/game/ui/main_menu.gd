extends Control


func _ready() -> void:
	theme = UiTheme.of(&"")
	%Picture.texture = VisualRegistry.picture("menu")
	# Each faction's button wears its own frame.
	%Dominion.theme = UiTheme.of(GameIds.DOMINION)
	%Clans.theme = UiTheme.of(GameIds.CLANS)
	%Dominion.pressed.connect(GameSession.start_match.bind(GameIds.DOMINION))
	%Clans.pressed.connect(GameSession.start_match.bind(GameIds.CLANS))
	%Settings.pressed.connect(func() -> void: add_child(SettingsPanel.new()))
	%Quit.pressed.connect(get_tree().quit)
	%Dominion.grab_focus()
