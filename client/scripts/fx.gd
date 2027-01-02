extends Control
## Everything that sparkles: particles, floating text, banners, sound.

const FIRE := [Color("fff0b0"), Color("ffd84a"), Color("f28c28"), Color("e2432f")]
const ICE := [Color("ffffff"), Color("8fdcff"), Color("3f7de0")]
const VOLT := [Color("ffffff"), Color("fff05a"), Color("f0c800")]
const SILVER := [Color("ffffff"), Color("c4c9cf"), Color("8c9199")]
const MANA := [Color("8fdcff"), Color("3f7de0"), Color("ffffff")]
const LEAF := [Color("b8ffa8"), Color("5fbf5a"), Color("ffffff")]
const HEX := [Color("d890ff"), Color("8a4fc8"), Color("4b2a7b")]
const BLOOD := [Color("ff8a75"), Color("e2432f"), Color("7a2230")]
const PARTY := [Color("ffd84a"), Color("e2432f"), Color("5fbf5a"), Color("8fdcff"), Color("d890ff")]

var muted := false
var shake := 0.0
var _bits: Array[Dictionary] = []
var _players: Array[AudioStreamPlayer] = []
var _next := 0
var _notice: Label


func _ready() -> void:
	mouse_filter = MOUSE_FILTER_IGNORE
	set_anchors_preset(PRESET_FULL_RECT)
	for i in 10:
		var p := AudioStreamPlayer.new()
		p.volume_db = -8.0
		add_child(p)
		_players.append(p)


func palette(element: String) -> Array:
	return {"ice": ICE, "electric": VOLT, "curse": HEX}.get(element, FIRE)


func sound(id: String) -> void:
	if muted:
		return
	var p := _players[_next]
	_next = (_next + 1) % _players.size()
	p.stream = load("res://assets/%s.wav" % id)
	p.pitch_scale = randf_range(0.94, 1.06)
	p.play()


func burst(pos: Vector2, colours: Array, count := 24, speed := 110.0, gravity := 160.0) -> void:
	for i in count:
		bit(pos, Vector2.from_angle(randf() * TAU) * speed * randf_range(0.2, 1.0), colours,
			randf_range(0.3, 0.8), gravity)


func bit(pos: Vector2, vel: Vector2, colours: Array, life := 0.6, gravity := 0.0) -> void:
	if _bits.size() < 1500:
		_bits.append({"p": pos, "v": vel, "c": colours, "t": 0.0, "life": life, "g": gravity,
			"s": randi_range(1, 5) * 0.5})


func _text(text: String, colour: Color, size_mult: int) -> Label:
	var l := Label.new()
	l.text = text
	l.scale = Vector2.ONE * size_mult
	l.add_theme_color_override("font_color", colour)
	l.add_theme_color_override("font_shadow_color", Color("120d18"))
	l.mouse_filter = MOUSE_FILTER_IGNORE
	add_child(l)
	l.reset_size()
	return l


func float_text(pos: Vector2, text: String, colour: Color, size_mult := 2) -> void:
	var l := _text(text, colour, size_mult)
	l.position = (pos - l.size * size_mult / 2.0 + Vector2(randi_range(-10, 10), 0)).round()
	l.position.y = maxf(l.position.y, 24)      # room to rise at the top of the table
	var t := create_tween()
	t.tween_property(l, "position:y", l.position.y - 26, 0.8).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_CUBIC)
	t.parallel().tween_property(l, "modulate:a", 0.0, 0.3).set_delay(0.6)
	t.tween_callback(l.queue_free)


## Red text that explains itself: rises slowly, then fades.
func notice(pos: Vector2, text: String) -> void:
	if is_instance_valid(_notice):
		_notice.queue_free()
	var l := _text(text, Color("ff6a55"), 1)
	_notice = l
	var back := StyleBoxFlat.new()
	back.bg_color = Color("120d18")
	back.border_color = Color("8c1f2c")
	back.set_border_width_all(1)
	back.content_margin_left = 6
	back.content_margin_right = 6
	back.content_margin_top = 2
	back.content_margin_bottom = 2
	l.add_theme_stylebox_override("normal", back)
	l.reset_size()
	l.z_index = 2      # above a raised card
	l.position = Vector2(clampf(pos.x - l.size.x / 2, 4, 636 - l.size.x), pos.y).round()
	var t := l.create_tween()
	t.tween_property(l, "position:y", l.position.y - 20, 2.2).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_CUBIC)
	t.parallel().tween_property(l, "modulate:a", 0.0, 0.7).set_delay(1.5)
	t.tween_callback(l.queue_free)


func banner(text: String, colour: Color, size_mult := 3, stay := 0.55) -> void:
	var strip := ColorRect.new()
	strip.color = Color(0.07, 0.05, 0.1, 0.85)
	var tall := 12 * size_mult + 4
	strip.position = Vector2(0, 146 - tall / 2.0)
	strip.size = Vector2(640, tall)
	strip.pivot_offset = Vector2(320, tall / 2.0)
	strip.scale.y = 0.0
	strip.mouse_filter = MOUSE_FILTER_IGNORE
	add_child(strip)
	var l := _text(text, colour, size_mult)
	var centre := roundf(320 - l.size.x * size_mult / 2.0)
	l.position = Vector2(-l.size.x * size_mult, 146 - l.size.y * size_mult / 2.0)
	var t := create_tween()
	t.tween_property(strip, "scale:y", 1.0, 0.12)
	t.parallel().tween_property(l, "position:x", centre, 0.25).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_BACK)
	t.tween_interval(stay)
	t.tween_property(l, "position:x", 660.0, 0.2).set_ease(Tween.EASE_IN).set_trans(Tween.TRANS_QUAD)
	t.parallel().tween_property(strip, "scale:y", 0.0, 0.2)
	t.tween_callback(strip.queue_free)
	t.tween_callback(l.queue_free)


func _process(delta: float) -> void:
	shake = move_toward(shake, 0.0, delta * 18.0)
	for b in _bits:
		b.t += delta
		b.v.y += b.g * delta
		b.p += b.v * delta
	_bits = _bits.filter(func(b): return b.t < b.life)
	queue_redraw()


func _draw() -> void:
	for b in _bits:
		var age: float = b.t / b.life
		var colours: Array = b.c
		var s: float = b.s if age < 0.6 else 0.5
		draw_rect(Rect2(b.p.snappedf(0.5), Vector2(s, s)), colours[mini(int(age * colours.size()), colours.size() - 1)])
