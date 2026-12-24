class_name FrameBox
extends StyleBox
## A bevelled metal frame with cut corners, drawn as vectors so that it is sharp at any size (UI-THEME-01).

const OUTLINE := Color("04060a")
const LEATHER := Color("7d4225")
const BONE := Color("e4d2ae")

var palette: UiPalette
## Size of the cut corner and width of the metal, in pixels.
var cut := 10.0
var metal := 4.0
var fill_top := UiPalette.FILL_TOP
var fill_bottom := UiPalette.FILL_BOTTOM
## Heavier metal on the corners.
var has_plates := false
## A gem in the middle of the upper edge.
var has_gem := false
## Cloth in the upper corners.
var has_cloth := false
## Light on the inner edge; transparent for none.
var glow := Color.TRANSPARENT


static func create(colors: UiPalette, cut_size: float, metal_width: float, padding: float) -> FrameBox:
	var box := FrameBox.new()
	box.palette = colors
	box.cut = cut_size
	box.metal = metal_width
	box.set_content_margin_all(padding)
	return box


## The large frame of the panels.
static func panel(colors: UiPalette, padding := 16.0) -> FrameBox:
	var box := create(colors, 16.0, 6.0, padding)
	box.has_plates = true
	return box


func _draw(item: RID, rect: Rect2) -> void:
	# Containers draw once before they have a size.
	if minf(rect.size.x, rect.size.y) <= 2.0 * metal:
		return
	var outer := _octagon(rect, cut)
	var inner := _octagon(rect.grow(-metal), cut - metal * 0.4)
	_gradient(item, outer, rect)
	for i in 8:
		var j := (i + 1) % 8
		var shade := _shade((outer[i] + outer[j]) / 2.0 - rect.get_center(), rect.size)
		RenderingServer.canvas_item_add_polygon(item, [outer[i], outer[j], inner[j], inner[i]],
			[shade.lightened(0.12), shade.lightened(0.12), shade.darkened(0.25), shade.darkened(0.25)])
	if has_cloth:
		for side: float in [-1.0, 1.0]:
			_cloth(item, rect, side)
	if has_plates:
		_plates(item, rect)
	_line(item, inner, OUTLINE, 1.5)
	_line(item, _octagon(rect.grow(-metal - 2.5), cut - metal * 0.4), glow if glow.a > 0.0 else Color(palette.trim, 0.55), 2.0 if glow.a > 0.0 else 1.0)
	_line(item, outer, OUTLINE, 1.5)
	if palette.is_bound and has_plates:
		_bindings(item, rect)
	if has_gem:
		_gem(item, Vector2(rect.get_center().x, rect.position.y))


func _get_draw_rect(rect: Rect2) -> Rect2:
	return rect.grow(16)


static func _octagon(rect: Rect2, corner: float) -> PackedVector2Array:
	var c := clampf(corner, 0.0, minf(rect.size.x, rect.size.y) / 2.0)
	var a := rect.position
	var b := rect.end
	return [Vector2(a.x + c, a.y), Vector2(b.x - c, a.y), Vector2(b.x, a.y + c), Vector2(b.x, b.y - c),
		Vector2(b.x - c, b.y), Vector2(a.x + c, b.y), Vector2(a.x, b.y - c), Vector2(a.x, a.y + c)]


# Light falls from the upper left.
func _shade(direction: Vector2, size: Vector2) -> Color:
	var lit := -(direction / size).normalized().dot(Vector2(0.45, 0.9))
	return palette.middle.lerp(palette.light if lit > 0.0 else palette.dark, absf(lit))


func _gradient(item: RID, shape: PackedVector2Array, rect: Rect2) -> void:
	var colors := PackedColorArray()
	for point in shape:
		colors.append(fill_top.lerp(fill_bottom, (point.y - rect.position.y) / maxf(rect.size.y, 1.0)))
	RenderingServer.canvas_item_add_polygon(item, shape, colors)


func _plates(item: RID, rect: Rect2) -> void:
	var width := metal * 1.9
	var reach := cut + 26.0
	for corner: Vector2 in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)]:
		var tip := rect.get_center() + corner * rect.size / 2.0
		var x := Vector2(-corner.x, 0)
		var y := Vector2(0, -corner.y)
		# Outline from one end around the corner to the other, on the outside and on the inside.
		var outside := [tip + x * reach, tip + x * cut, tip + y * cut, tip + y * reach]
		var inside := [tip + x * (reach - 8.0) + y * width, tip + x * (cut + width * 0.45) + y * width,
			tip + y * (cut + width * 0.45) + x * width, tip + y * (reach - 8.0) + x * width]
		var base := _shade(corner, Vector2.ONE)
		var bright := base.lightened(0.28)
		var shaded := base.darkened(0.15)
		for i in 3:
			RenderingServer.canvas_item_add_polygon(item, [outside[i], outside[i + 1], inside[i + 1], inside[i]], [bright, bright, shaded, shaded])
		var outline := PackedVector2Array(outside)
		for i in 4:
			outline.append(inside[3 - i])
		_line(item, outline, OUTLINE, 1.2)
		var rivet := tip + (x + y) * (cut * 0.5 + width * 0.55)
		RenderingServer.canvas_item_add_circle(item, rivet, 2.6, OUTLINE)
		RenderingServer.canvas_item_add_circle(item, rivet - Vector2(0.4, 0.4), 1.7, palette.light)


func _cloth(item: RID, rect: Rect2, side: float) -> void:
	var edge := rect.position.x + metal if side < 0.0 else rect.end.x - metal
	var top := rect.position.y + metal
	var size := 26.0
	RenderingServer.canvas_item_add_polygon(item,
		[Vector2(edge - side * cut, top), Vector2(edge - side * (cut + size), top), Vector2(edge, top + cut + size), Vector2(edge, top + cut)],
		[palette.trim, palette.trim.darkened(0.2), palette.trim.darkened(0.45), palette.trim.darkened(0.2)])


# Leather straps over the metal and a tusk on each upper corner.
func _bindings(item: RID, rect: Rect2) -> void:
	for at: float in [0.24, 0.8]:
		for edge: float in [rect.position.y, rect.end.y - metal]:
			for band in 3:
				var x := rect.position.x + rect.size.x * at + band * 6.0
				var strap := Rect2(x, edge - 2.0, 5.0, metal + 4.0)
				RenderingServer.canvas_item_add_rect(item, strap.grow(1.0), OUTLINE)
				RenderingServer.canvas_item_add_rect(item, strap, LEATHER.lightened(0.12 * (2 - band)))
	for side: float in [-1.0, 1.0]:
		var foot := Vector2(rect.position.x + 12.0 if side < 0.0 else rect.end.x - 12.0, rect.position.y + 14.0)
		var tusk := PackedVector2Array()
		# Outer edge to the tip, then the inner edge back.
		for point: Vector2 in [Vector2(-6, 0), Vector2(-7, -12), Vector2(-3, -21), Vector2(4, -28), Vector2(4, -17), Vector2(6, -8), Vector2(6, 1)]:
			tusk.append(foot + Vector2(point.x * -side, point.y))
		var colors := PackedColorArray()
		for i in tusk.size():
			colors.append(BONE if i < 4 else BONE.darkened(0.4))
		RenderingServer.canvas_item_add_polygon(item, tusk, colors)
		_line(item, tusk, OUTLINE, 1.2)


func _gem(item: RID, at: Vector2) -> void:
	for side: float in [-1.0, 1.0]:
		var wing := PackedVector2Array([at + Vector2(side * 10, -5), at + Vector2(side * 52, -5), at + Vector2(side * 66, 5), at + Vector2(side * 26, 6), at + Vector2(side * 10, 13)])
		RenderingServer.canvas_item_add_polygon(item, wing, [palette.light, palette.middle, palette.dark, palette.dark, palette.middle])
		_line(item, wing, OUTLINE, 1.2)
	var gem := PackedVector2Array([at + Vector2(-13, -6), at + Vector2(13, -6), at + Vector2(0, 11)])
	RenderingServer.canvas_item_add_circle(item, at + Vector2(0, 1), 15.0, Color(palette.accent, 0.14))
	RenderingServer.canvas_item_add_polygon(item, gem, [palette.accent.lightened(0.45), palette.accent, palette.accent.darkened(0.35)])
	_line(item, gem, OUTLINE, 1.5)


static func _line(item: RID, shape: PackedVector2Array, color: Color, width: float) -> void:
	var closed := shape.duplicate()
	closed.append(shape[0])
	RenderingServer.canvas_item_add_polyline(item, closed, [color], width, true)
