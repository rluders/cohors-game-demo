class_name UiTheme
## Builds the Godot theme of a faction: fonts, frames, buttons and bars. Every screen uses one of these themes, so
## no control sets its own colours.

const TITLE_FONT := "res://assets/ui/fonts/cinzel.ttf"
const TEXT_FONT := "res://assets/ui/fonts/inter.ttf"
const ICON_PATH := "res://assets/ui/icons/icon_%s.svg"
const DISABLED_TINT := Color(0.55, 0.55, 0.58)

static var _themes := {}


## The theme of a faction; the neutral one for an empty id.
static func of(faction: StringName) -> Theme:
	if not _themes.has(faction):
		_themes[faction] = _build(UiPalette.of(faction))
	return _themes[faction]


static func icon(id: StringName) -> Texture2D:
	return VisualRegistry.mipmapped(ICON_PATH % id)


static func _build(palette: UiPalette) -> Theme:
	var theme := Theme.new()
	theme.default_font = _weighted(TEXT_FONT, 500)
	theme.default_font_size = 16
	theme.set_color("font_color", "Label", UiPalette.TEXT)
	theme.set_color("font_outline_color", "Label", Color(0, 0, 0, 0.8))
	theme.set_constant("outline_size", "Label", 3)

	theme.set_type_variation("TitleLabel", "Label")
	theme.set_font("font", "TitleLabel", _weighted(TITLE_FONT, 700))
	theme.set_font_size("font_size", "TitleLabel", 24)
	theme.set_type_variation("BannerLabel", "TitleLabel")
	theme.set_font_size("font_size", "BannerLabel", 46)
	theme.set_type_variation("NumberLabel", "Label")
	theme.set_font("font", "NumberLabel", _weighted(TEXT_FONT, 700))
	theme.set_font_size("font_size", "NumberLabel", 20)
	theme.set_type_variation("MutedLabel", "Label")
	theme.set_color("font_color", "MutedLabel", UiPalette.MUTED)

	theme.set_stylebox("panel", "PanelContainer", FrameBox.panel(palette))
	theme.set_type_variation("CrestPanel", "PanelContainer")
	var crest := FrameBox.panel(palette, 20.0)
	crest.has_gem = true
	crest.has_cloth = true
	theme.set_stylebox("panel", "CrestPanel", crest)
	theme.set_type_variation("SlimPanel", "PanelContainer")
	var slim := FrameBox.create(palette, 9.0, 3.0, 8.0)
	slim.content_margin_left = 14.0
	slim.content_margin_right = 14.0
	theme.set_stylebox("panel", "SlimPanel", slim)
	theme.set_type_variation("SocketPanel", "PanelContainer")
	var socket := FrameBox.create(palette, 8.0, 2.0, 4.0)
	socket.fill_top = Color("0a0f17")
	socket.palette = palette
	theme.set_stylebox("panel", "SocketPanel", socket)

	_add_buttons(theme, palette, "Button", 11.0, 3.0, 12.0)
	theme.set_font("font", "Button", _weighted(TITLE_FONT, 700))
	theme.set_font_size("font_size", "Button", 21)
	theme.set_color("font_color", "Button", UiPalette.TEXT)
	theme.set_color("font_hover_color", "Button", Color.WHITE)
	theme.set_color("font_focus_color", "Button", Color.WHITE)
	theme.set_color("font_pressed_color", "Button", Color.WHITE)
	theme.set_color("font_disabled_color", "Button", UiPalette.MUTED)
	theme.set_type_variation("SlotButton", "Button")
	_add_buttons(theme, palette, "SlotButton", 9.0, 3.0, 5.0)

	var trough := FrameBox.create(palette, 4.0, 2.0, 0.0)
	trough.fill_top = Color("05080c")
	theme.set_stylebox("background", "ProgressBar", trough)
	theme.set_stylebox("fill", "ProgressBar", bar_fill(palette.accent))

	var tooltip := FrameBox.create(palette, 9.0, 2.0, 12.0)
	tooltip.glow = Color(palette.accent, 0.6)
	theme.set_stylebox("panel", "TooltipPanel", tooltip)
	theme.set_color("font_color", "TooltipLabel", UiPalette.TEXT)
	theme.set_font_size("font_size", "TooltipLabel", 16)
	return theme


static func bar_fill(color: Color) -> StyleBoxFlat:
	var fill := StyleBoxFlat.new()
	fill.bg_color = color
	fill.border_color = color.lightened(0.35)
	fill.border_width_top = 2
	fill.set_corner_radius_all(2)
	fill.set_expand_margin_all(-3)
	return fill


static func _add_buttons(theme: Theme, palette: UiPalette, type: String, cut: float, metal: float, padding: float) -> void:
	var normal := FrameBox.create(palette, cut, metal, padding)
	var hover := FrameBox.create(palette, cut, metal, padding)
	hover.fill_top = UiPalette.FILL_TOP.lerp(palette.accent, 0.22)
	hover.fill_bottom = UiPalette.FILL_BOTTOM.lerp(palette.accent, 0.1)
	hover.glow = palette.accent
	var pressed := FrameBox.create(palette, cut, metal, padding)
	pressed.fill_top = palette.accent.darkened(0.6)
	pressed.fill_bottom = palette.accent.darkened(0.35)
	pressed.glow = palette.accent.lightened(0.3)
	var disabled := FrameBox.create(UiPalette._create("6a6d72", "44474c", "202226", "303338", "505358", false), cut, metal, padding)
	theme.set_stylebox("normal", type, normal)
	theme.set_stylebox("hover", type, hover)
	theme.set_stylebox("pressed", type, pressed)
	theme.set_stylebox("disabled", type, disabled)
	var focus := FrameBox.create(palette, cut, metal, padding)
	focus.fill_top = Color.TRANSPARENT
	focus.fill_bottom = Color.TRANSPARENT
	focus.glow = palette.accent
	theme.set_stylebox("focus", type, focus)


static func _weighted(path: String, weight: int) -> FontVariation:
	var variation := FontVariation.new()
	variation.base_font = load(path)
	variation.variation_opentype = {TextServerManager.get_primary_interface().name_to_tag("wght"): weight}
	return variation
