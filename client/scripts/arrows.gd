extends Control
## Who is casting at whom, and where you are aiming.

var main: Control      # knows where the mouse is
var links: Array[Dictionary] = []    # {from, to, colour}
var aim_from := Vector2.INF
var aim_card := 0      # aim from this hand card instead, wherever it is right now


func _process(_delta: float) -> void:
	queue_redraw()


func _draw() -> void:
	for l in links:
		_arrow(l.from, l.to, l.colour)
	if main.card_at.has(aim_card):
		aim_from = main.card_at[aim_card].pos + Vector2(42, 10)
	if aim_from != Vector2.INF and main.pointer != Vector2.INF:
		_arrow(aim_from, main.pointer, Color("ffd84a"))


## A solid sweep that swells towards its target, with a slow glint running along it.
func _arrow(from: Vector2, to: Vector2, colour: Color) -> void:
	var far := from.distance_to(to)
	if far < 14:
		return
	var bend := (from + to) / 2 + Vector2(0, -minf(34, far * 0.22))
	var way := (to - bend).normalized()
	var neck := to - way * 11
	# With many targets the sweeps are slimmer, so the table stays readable.
	var girth := 2.0 if links.size() > 3 else 3.0
	var left := PackedVector2Array()
	var right := PackedVector2Array()
	var glint := fmod(Time.get_ticks_msec() / 1600.0, 1.4)
	var tints := PackedColorArray()
	for i in 21:
		var t := i / 20.0
		var p := from.lerp(bend, t).lerp(bend.lerp(neck, t), t)
		var side := (bend - from).lerp(neck - bend, t).normalized().orthogonal() * (0.4 + girth * t)
		left.append(p + side)
		right.append(p - side)
		var c := colour.lerp(Color.WHITE, 0.55 * maxf(0.0, 1.0 - absf(t - glint) * 7.0))
		c.a = 0.15 + 0.75 * t
		tints.append(c)
	var wing := way.orthogonal() * (girth + 5)
	var head := PackedVector2Array([to, neck - way * 2 + wing, neck, neck - way * 2 - wing])
	var dark := Color(0.07, 0.05, 0.1, 0.55)
	for i in 20:
		var grow := (left[i] - right[i]).normalized()
		draw_colored_polygon([left[i] + grow, left[i + 1] + grow, right[i + 1] - grow, right[i] - grow],
			Color(dark, dark.a * (i + 1) / 20.0))
	draw_colored_polygon([to + way * 2, neck - way * 3.5 + wing * 1.2, neck - way, neck - way * 3.5 - wing * 1.2], dark)
	for i in 20:
		draw_polygon([left[i], left[i + 1], right[i + 1], right[i]], [tints[i], tints[i + 1], tints[i + 1], tints[i]])
	draw_colored_polygon(head, Color(colour, 0.95))
