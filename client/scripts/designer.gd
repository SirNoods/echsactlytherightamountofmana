extends ColorRect
## The "Design wizard" screen. Sits over whatever else is showing.

signal done(look: Dictionary)

const Wizard := preload("res://scripts/wizard.gd")
const Fx := preload("res://scripts/fx.gd")

var main: Control      # borrows its label, button and panel builders
var look := {}
var _portrait: TextureRect
var _rows: Control
var _clock := 0.0
var _hop := 0.0


func _ready() -> void:
	color = Color(0.05, 0.03, 0.08, 0.82)
	set_anchors_preset(PRESET_FULL_RECT)
	var title: Label = main._label("DESIGN YOUR WIZARD", Rect2(80, 12, 240, 14), main.GOLD, true, self)
	title.scale = Vector2(2, 2)
	main._panel(Rect2(40, 48, 220, 260), "panel_turn", self)
	var halo: TextureRect = main._sprite("glow", Vector2(70, 76), self)
	halo.modulate = Color(0.75, 0.6, 1.4, 0.8)
	_portrait = TextureRect.new()
	_portrait.scale = Vector2(6, 6)
	_portrait.position = Vector2(54, 82)
	_portrait.mouse_filter = MOUSE_FILTER_IGNORE
	add_child(_portrait)
	main._panel(Rect2(272, 48, 328, 260), "panel", self)
	_rows = Control.new()
	add_child(_rows)
	main._button("Surprise me", Rect2(40, 314, 220, 28), func():
		var mine: int = look.colour
		look = Wizard.random_look()
		look.colour = mine
		_refresh(), self)
	main._button("Cancel", Rect2(272, 314, 100, 28), hide, self)
	main._button("Wear it", Rect2(380, 314, 220, 28), func():
		hide()
		main.fx.sound("cast")
		done.emit(look), self, true)


func open(current: Dictionary) -> void:
	look = Wizard.tidy(current)
	show()
	_refresh()


func _refresh() -> void:
	_hop = 1.0
	for c in _rows.get_children():
		_rows.remove_child(c)
		c.queue_free()
	for i in Wizard.OPTIONS.size():
		var key: String = Wizard.OPTIONS[i][0]
		var choices: Array = Wizard.OPTIONS[i][2]
		var y := 52 + i * 21
		main._label(Wizard.OPTIONS[i][1], Rect2(284, y + 4, 80, 12), main.GREY, false, _rows)
		if choices[0] is Color:
			for n in choices.size():
				_swatch(key, n, choices[n], Vector2(372 + n * 21, y + 1))
		else:
			main._button("<", Rect2(370, y, 24, 20), _step.bind(key, -1, choices.size()), _rows)
			main._label(choices[look[key]], Rect2(398, y + 4, 156, 12), main.INK, true, _rows)
			main._button(">", Rect2(558, y, 24, 20), _step.bind(key, 1, choices.size()), _rows)


func _swatch(key: String, n: int, colour: Color, pos: Vector2) -> void:
	var b: Button = main._button("", Rect2(pos, Vector2(18, 18)), _pick.bind(key, n), _rows)
	var box := StyleBoxFlat.new()
	box.bg_color = colour
	box.border_color = main.INK if look[key] == n else Color("120d18")
	box.set_border_width_all(2 if look[key] == n else 1)
	box.anti_aliasing = false
	for style in ["normal", "hover", "pressed"]:
		b.add_theme_stylebox_override(style, box)


func _step(key: String, by: int, count: int) -> void:
	_pick(key, posmod(look[key] + by, count))


func _pick(key: String, n: int) -> void:
	look[key] = n
	_refresh()


func _process(delta: float) -> void:
	if not visible:
		return
	_clock += delta
	_hop = move_toward(_hop, 0.0, delta * 5.0)
	_portrait.texture = Wizard.tex(look, fmod(_clock, 3.7) < 0.13)
	_portrait.position.y = 82 - snappedf(sin(_hop * PI) * 8 + sin(_clock * 2.0) + 1, 0.5)
