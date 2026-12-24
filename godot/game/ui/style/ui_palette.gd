class_name UiPalette
## Colours of the interface, from the theme brief (UI-THEME-01): one neutral set and one for each faction.

const TEXT := Color("ece4d2")
const MUTED := Color("a39d8f")
const WARNING := Color("f2b84b")
const DANGER := Color("f0533f")
const HEALTHY := Color("5fc64f")
const FILL_TOP := Color("131d2b")
const FILL_BOTTOM := Color("070b12")

## Frame metal from lit to shaded.
var light: Color
var middle: Color
var dark: Color
## Banner cloth.
var trim: Color
## Glow of gems, focus and progress.
var accent: Color
## Frames are bound with leather straps and tusks.
var is_bound := false


static func of(faction: StringName) -> UiPalette:
	match faction:
		GameIds.DOMINION:
			return _create("ccd4de", "76808f", "2f3641", "2356b4", "35d6ee", false)
		GameIds.CLANS:
			return _create("a89a8d", "5f534a", "2a2421", "a02a26", "ee4a38", true)
	return _create("dcbc7e", "93733f", "43341d", "8a6a35", "35d6ee", false)


static func _create(light_hex: String, middle_hex: String, dark_hex: String, trim_hex: String, accent_hex: String, bound: bool) -> UiPalette:
	var palette := UiPalette.new()
	palette.light = Color(light_hex)
	palette.middle = Color(middle_hex)
	palette.dark = Color(dark_hex)
	palette.trim = Color(trim_hex)
	palette.accent = Color(accent_hex)
	palette.is_bound = bound
	return palette
