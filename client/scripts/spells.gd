extends Control
## What a spell looks like between leaving its card and hitting somebody.
## Small spells throw something. Big ones take over the whole arena for a moment.

const Fx := preload("res://scripts/fx.gd")
const MIDDLE := Vector2(320, 148)      # the rune circle on the table

# Seconds from the first spark to the hit. Anything not listed takes 0.55.
const LEAD := {"arrow": 0.5, "fireball": 0.7, "meteor": 1.15, "armageddon": 1.5, "implosion": 0.85,
	"icebolt": 0.5, "blizzard": 1.25, "boomerang": 0.6, "freeze": 0.7, "grasp": 0.7,
	"lightning": 0.65, "explosion": 1.0, "flash": 0.6, "arc": 0.6, "paralyse": 0.6,
	"elder": 0.9, "younger": 0.9, "vigour": 0.9, "even": 0.9, "odd": 0.9}

var fx: Control
var calm := false           # no bright flashes, lightning holds still
var weather := ""           # element of the storm that is raging, if any
var clock := 0.0
var snow := 0.0             # how much of each fills the air, 0 to 1
var embers := 0.0
var frost := 0.0            # ice creeping in from the edges of the screen
var runes := 0.0            # glow of the circle on the table
var _gale := {"snow": 0.0, "embers": 0.0, "frost": 0.0, "runes": 0.0}   # until when each one is driven up
var _veils: Array[Dictionary] = []
var _shots: Array[Dictionary] = []
var _rings: Array[Dictionary] = []
var _bolts: Array[Dictionary] = []
var _blocks: Array[Dictionary] = []
var _rough := PackedFloat32Array()
var _next_flash := 4.0


func _ready() -> void:
	mouse_filter = MOUSE_FILTER_IGNORE
	set_anchors_preset(PRESET_FULL_RECT)
	# The outline of the ice: spikes of many sizes grown into each other.
	_rough.resize(320)
	_rough.fill(0.08)
	for spike in 60:
		var tip := randi_range(0, 319)
		var tall := randf_range(0.2, 1.0)
		var foot := randi_range(3, 10)
		for x in range(maxi(0, tip - foot), mini(320, tip + foot)):
			_rough[x] = maxf(_rough[x], tall * pow(1.0 - absf(x - tip) / foot, 1.4))


func lead(id: String) -> float:
	return LEAD.get(id, 0.55)


func clear() -> void:
	weather = ""
	for k in _gale:
		_gale[k] = 0.0
	for list in [_veils, _shots, _rings, _bolts, _blocks]:
		list.clear()


## Play the spell. It reaches everyone in `goals` after lead(id) seconds.
func cast(id: String, element: String, from: Vector2, caster: Vector2, goals: Array) -> void:
	var secs := lead(id)
	if goals.is_empty():
		goals = [MIDDLE]
	var first: Vector2 = goals[0]
	match id:
		"arrow":
			_charge(from, Fx.FIRE, 0.12)
			_throw("arrow", from, first, 0.12, secs, Fx.FIRE)
		"fireball":
			_charge(from, Fx.FIRE, 0.25)
			_throw("ball", from, first, 0.25, secs, Fx.FIRE, 7.0)
			_after(secs, _boom.bind(first, Fx.FIRE, 60, 5.0))
		"meteor":
			fx.sound("rumble")
			veil(Color("5a1408"), 0.5, 2.0)
			_blow("embers", 1.6)
			for i in goals.size():
				var at: Vector2 = goals[i]
				_throw("ball", at + Vector2(230 - i * 60, -260), at, secs - 0.6, secs + i * 0.05, Fx.FIRE, 15.0 if i == 0 else 8.0)
				_after(secs + i * 0.05, _boom.bind(at, Fx.FIRE, 110 if i == 0 else 60, 9.0))
		"armageddon":
			fx.sound("rumble")
			veil(Color("2a0406"), 0.72, 2.8)
			_blow("embers", 2.6)
			for i in 11:
				var at := Vector2(60 + (i * 197) % 520, 70 + (i * 83) % 170)
				var hit := 0.45 + i * 0.09
				_throw("ball", at + Vector2(150, -270), at, hit - 0.4, hit, Fx.FIRE, 6.0 + i % 3 * 3)
				_after(hit, _boom.bind(at, Fx.FIRE, 45, 4.0))
			_after(secs, func():
				veil(Color("ffe2a8"), 0.6, 0.7, 0.05)
				_boom(MIDDLE, Fx.FIRE, 420, 13.0)
				fx.burst(MIDDLE, Fx.FIRE, 160, 330, 40))
		"implosion":
			veil(Color("120d18"), 0.45, 1.3)
			for goal in goals:
				_charge(goal, Fx.HEX, secs - 0.1, 90)
			_after(secs, func():
				for goal in goals:
					_boom(goal, Fx.MANA, 80, 6.0))
		"icebolt":
			_charge(from, Fx.ICE, 0.12)
			_throw("shard", from, first, 0.12, secs, Fx.ICE, 9.0)
		"blizzard":
			_blizzard(goals, secs)
		"boomerang":
			_throw("spin", from, first, 0.05, secs, Fx.ICE, 9.0, 60)
			_throw("spin", first, caster, secs, secs + 0.5, Fx.ICE, 9.0, 60)
		"vampiric":
			_throw("orb", from, first, 0.0, secs, Fx.BLOOD, 4.0, 25)
			for i in 6:      # life flows back to the caster
				_throw("orb", first, caster, secs + i * 0.06, secs + 0.5 + i * 0.06, Fx.BLOOD, 3.0, 40 - i * 16)
		"freeze", "grasp":
			veil(Color("9fdcff"), 0.22, 1.2)
			_blow("frost", 0.7)
			_charge(first, Fx.ICE, secs - 0.15, 70)
			_after(secs - 0.1, func():
				_blocks.append({"p": first, "t": 0.0, "life": 1.3}))
		"lightning":
			veil(Color("0a0a24"), 0.62, 1.2)
			_charge(first, Fx.VOLT, 0.45, 50)
			_after(secs - 0.05, func():
				_sky_bolt(first)
				veil(Color("dff4ff"), 0.45, 0.3, 0.05)
				fx.shake = 6.0
				fx.sound("thunder"))
		"explosion":
			veil(Color("0a0a24"), 0.6, 1.7)
			_charge(from, Fx.VOLT, 0.75, 130)
			fx.sound("electric")
			_after(secs - 0.08, func():
				veil(Color("dff4ff"), 0.55, 0.4, 0.05)
				_rings.append({"p": from, "t": 0.0, "life": 0.7, "r": 420.0, "c": Fx.VOLT})
				fx.shake = 9.0
				fx.sound("thunder")
				fx.burst(from, Fx.VOLT, 120, 260, 0)
				for goal in goals:
					bolt(from, goal, 0.5, 3.0)
				for i in 9:
					bolt(from, from + Vector2.from_angle(i * TAU / 9 + 0.2) * randf_range(120, 260), 0.35, 1.0))
		"flash":
			_charge(from, Fx.VOLT, secs - 0.1, 80)
			_after(secs - 0.05, func():
				veil(Color("fffbe0"), 0.8, 1.0, 0.05)
				bolt(from, first, 0.3, 2.0))
		"arc":
			veil(Color("0a0a24"), 0.4, 1.0)
			_charge(from, Fx.VOLT, 0.4, 50)
			_after(secs - 0.05, func():
				var last := from
				for goal in goals:
					bolt(last, goal, 0.5, 2.5)
					last = goal)
		"paralyse":
			_throw("orb", from, first, 0.0, secs, Fx.VOLT, 5.0, 20)
			for i in 9:
				_after(secs + i * 0.08, func():
					var a := first + Vector2(randf_range(-55, 55), randf_range(-22, 22))
					bolt(a, first + Vector2(randf_range(-55, 55), randf_range(-22, 22)), 0.12, 1.0))
		_:
			_plain(element, from, goals, secs)


func _plain(element: String, from: Vector2, goals: Array, secs: float) -> void:
	if element == "curse":
		fx.sound("curse")
		veil(Color("1d0b33"), 0.62, 1.9)
		_blow("runes", 1.3)
		_charge(MIDDLE, Fx.HEX, 0.4, 110)
		for goal in goals:
			if goal != MIDDLE:
				for i in 3:
					_throw("orb", MIDDLE, goal, 0.35 + i * 0.05, secs, Fx.HEX, 3.0, (i - 1) * 45)
		return
	var colours: Array = Fx.LEAF if element == "heal" else (Fx.MANA if element == "" else fx.palette(element))
	for goal in goals:
		_charge(from, colours, 0.1)
		_throw("orb", from, goal, 0.1, secs, colours, 4.0, 20)


func _blizzard(goals: Array, secs: float) -> void:
	fx.sound("wind")
	veil(Color("8fc8ff"), 0.27, 2.7)
	_blow("snow", 2.0)
	_blow("frost", 1.7)
	_after(0.3, func(): fx.shake = 3.0)
	for goal in goals:
		if goal == MIDDLE:
			continue
		for i in 5:
			var at: Vector2 = goal + Vector2(-44 + i * 22, (i % 2) * 10 - 5)
			var hit := secs - 0.12 + i * 0.06
			_throw("shard", at + Vector2(-110, -190), at, hit - 0.32, hit, Fx.ICE, 9.0)
	_after(secs, func():
		fx.shake = 7.0
		for goal in goals:
			_boom(goal, Fx.ICE, 70, 6.0))


## An event storm sweeps in. What stays behind is the weather.
func storm(element: String) -> void:
	match element:
		"ice":
			_blizzard([MIDDLE], 0.9)
		"fire":
			fx.sound("rumble")
			veil(Color("7a1e08"), 0.5, 2.4)
			_blow("embers", 2.0)
			_after(0.4, func():
				fx.shake = 5.0
				for i in 5:
					_boom(Vector2(80 + i * 120, 340), Fx.FIRE, 70, 5.0))
		"electric":
			veil(Color("0a0a24"), 0.66, 2.3)
			for i in 4:
				_after(0.25 + i * 0.3, func():
					_sky_bolt(Vector2(110 + (i * 173) % 430, 90 + i * 25))
					fx.shake = 5.0
					fx.sound("thunder" if i % 2 == 0 else "electric"))
			_after(0.25, veil.bind(Color("dff4ff"), 0.35, 0.3, 0.05))


## Tints the whole arena. One that rises in under a quarter of a second is a flash.
func veil(colour: Color, strength: float, secs: float, rise := 0.25) -> void:
	if calm and rise < 0.25:
		return
	_veils.append({"c": colour, "a": strength, "t": 0.0, "life": secs, "rise": rise})


func bolt(from: Vector2, to: Vector2, life := 0.3, wide := 2.0) -> void:
	if calm:
		life = maxf(life, 0.6)
	_bolts.append({"a": from, "b": to, "t": life, "life": life, "w": wide})


func _sky_bolt(to: Vector2) -> void:
	var top := Vector2(to.x + randf_range(-60, 60), -10)
	bolt(top, to, 0.45, 4.0)
	for i in 3:
		var fork := top.lerp(to, 0.3 + i * 0.2)
		bolt(fork, fork + Vector2(randf_range(-80, 80), randf_range(30, 70)), 0.35, 1.0)
	_rings.append({"p": to, "t": 0.0, "life": 0.4, "r": 70.0, "c": Fx.VOLT})
	fx.burst(to, Fx.VOLT, 50, 170)


func _blow(what: String, secs: float) -> void:
	_gale[what] = maxf(_gale[what], clock + secs)


func _after(secs: float, action: Callable) -> void:
	var t := create_tween()
	t.tween_interval(maxf(secs, 0.001))
	t.tween_callback(action)


func _throw(kind: String, a: Vector2, b: Vector2, start: float, hit: float, colours: Array, size_ := 5.0, bend := 0.0) -> void:
	_shots.append({"k": kind, "a": a, "b": b, "t": -start, "life": maxf(hit - start, 0.05), "c": colours, "s": size_,
		"side": (b - a).orthogonal().normalized() * bend, "p": a})


## Sparks are pulled in from all around.
func _charge(at: Vector2, colours: Array, secs: float, reach := 45.0) -> void:
	for i in int(24 + reach * 0.4):
		var way := Vector2.from_angle(randf() * TAU)
		var far := reach * randf_range(0.5, 1.0)
		fx.bit(at + way * far, -way * far / maxf(secs, 0.15), colours, maxf(secs, 0.15))


func _boom(at: Vector2, colours: Array, reach: float, jolt: float) -> void:
	_rings.append({"p": at, "t": 0.0, "life": 0.3 + reach / 700.0, "r": reach, "c": colours})
	fx.burst(at, colours, int(30 + reach * 0.4), 60 + reach)
	fx.shake = maxf(fx.shake, jolt)
	fx.sound("ice" if colours == Fx.ICE else "fire")


func _shot_at(s: Dictionary, k: float) -> Vector2:
	return s.a.lerp(s.b, k) + s.side * sin(k * PI)


func _process(delta: float) -> void:
	clock += delta
	var rest := {"snow": 0.16 if weather == "ice" else 0.0, "embers": 0.35 if weather == "fire" else 0.0,
		"frost": 0.12 if weather == "ice" else 0.0, "runes": 0.0}
	for k in rest:
		var goal: float = 1.0 if clock < _gale[k] else rest[k]
		set(k, move_toward(get(k), goal, delta * (2.2 if goal > get(k) else 0.9)))
	if weather == "electric" and clock > _next_flash:      # far off thunder
		_next_flash = clock + randf_range(5, 10)
		veil(Color("8fb4ff"), 0.13, 0.5, 0.1)
		var x := randf_range(140, 500)
		bolt(Vector2(x, -6), Vector2(x + randf_range(-40, 40), randf_range(40, 70)), 0.25, 1.0)

	for s in _shots:
		s.t += delta
		if s.t >= 0.0:
			var k := clampf(s.t / s.life, 0, 1)
			s.p = _shot_at(s, k * k * 0.6 + k * 0.4)
			for i in mini(1 + int(s.s / 3), 5):
				fx.bit(s.p + Vector2(randf_range(-1, 1), randf_range(-1, 1)) * s.s * 0.6,
					Vector2(randf_range(-14, 14), randf_range(-14, 14)), s.c, 0.4)
	_shots = _shots.filter(func(s): return s.t < s.life)
	for list in [_veils, _rings, _blocks]:
		for e in list:
			e.t += delta
	for b in _bolts:
		b.t -= delta
	_veils = _veils.filter(func(e): return e.t < e.life)
	_rings = _rings.filter(func(e): return e.t < e.life)
	_blocks = _blocks.filter(func(e): return e.t < e.life)
	_bolts = _bolts.filter(func(b): return b.t > 0.0)
	queue_redraw()


func _draw() -> void:
	for v in _veils:
		var a: float = minf(v.t / v.rise, 1.0) * minf((v.life - v.t) / (v.life * 0.45), 1.0)
		draw_rect(Rect2(-20, -20, 680, 400), Color(v.c, v.a * a))
	if runes > 0.0:
		for r in [95.0, 80.0]:
			_ellipse(MIDDLE, r, Color(Fx.HEX[1], runes * 0.5), 4.0)
			_ellipse(MIDDLE, r, Color(Fx.HEX[0], runes), 1.5)
	if frost > 0.0:
		_draw_frost()
	for s in _shots:
		if s.t >= 0.0:
			_draw_shot(s)
	for r in _rings:
		var k: float = r.t / r.life
		var fade := 1.0 - k
		var wide := sqrt(k) * float(r.r)
		_ellipse(r.p, wide, Color(r.c[1], fade * 0.7), 5.0 * fade + 1)
		_ellipse(r.p, wide, Color(r.c[0], fade), 1.5)
	for b in _blocks:
		_draw_block(b)
	for b in _bolts:
		var fade: float = b.t / b.life
		var bits := maxi(4, int(b.a.distance_to(b.b) / 16))
		var points := PackedVector2Array([b.a])
		for i in range(1, bits):
			var kink := Vector2(randf_range(-7, 7), randf_range(-7, 7))
			if calm:
				kink = Vector2(sin(i * 12.9 + b.b.x), sin(i * 78.2 + b.b.y)) * 7
			points.append((b.a.lerp(b.b, float(i) / bits) + kink).snappedf(0.5))
		points.append(b.b)
		draw_polyline(points, Color(Fx.VOLT[2], 0.35 * fade), b.w * 3)
		draw_polyline(points, Color(Fx.VOLT[1], fade), b.w)
		draw_polyline(points, Color(1, 1, 1, fade), maxf(0.5, b.w * 0.4))
	_draw_air()


func _ellipse(at: Vector2, r: float, colour: Color, wide: float) -> void:
	var points := PackedVector2Array()
	for i in 49:
		points.append(at + Vector2(cos(i * TAU / 48), sin(i * TAU / 48) / 1.45) * r)
	draw_polyline(points, colour, wide)


## Every flake follows its own fixed path, so there is nothing to keep track of.
func _draw_air() -> void:
	var gust := maxf(0.0, snow - 0.2)
	for i in int(snow * 420):
		var fast := 0.6 + (i * 37 % 100) / 100.0
		var p := Vector2(fposmod(i * 97.3 + clock * (24 + 430 * minf(1.0, gust * 4)) * fast, 680) - 20,
			fposmod(i * 61.7 + clock * (30 + 90 * minf(1.0, gust * 4)) * fast, 380) - 10)
		if gust > 0.0 and i % 3 == 0:
			draw_line(p, p - Vector2(16, 4) * fast, Color(0.9, 0.97, 1, 0.7), 1.5)
		else:
			var s := 1.0 + (i % 4) * 0.5
			draw_rect(Rect2(p.snappedf(0.5), Vector2(s, s)), Color(0.93, 0.98, 1, 0.8))
	for i in int(embers * 180):
		var fast := 0.5 + (i * 53 % 100) / 100.0
		var y := fposmod(-i * 71.9 - clock * (26 + 150 * embers) * fast, 380) - 10
		var p := Vector2(fposmod(i * 113.1 + sin(clock * 2 + i) * 9 + clock * 12, 660) - 10, y)
		var s := 0.5 + (i % 3) * 0.5
		draw_rect(Rect2(p.snappedf(0.5), Vector2(s, s)), Color(Fx.FIRE[1 + i % 3], 0.35 + 0.6 * y / 380.0))


func _draw_frost() -> void:
	for layer in [[1.0, Color(0.56, 0.86, 1, 0.4)], [0.6, Color(0.85, 0.96, 1, 0.55)], [0.25, Color(1, 1, 1, 0.8)]]:
		for i in 320:
			var d := roundf(_rough[i] * 46 * frost * layer[0])
			var o := roundf(_rough[319 - i] * 46 * frost * layer[0])
			draw_rect(Rect2(i * 2, 0, 2, d), layer[1])
			draw_rect(Rect2(i * 2, 360 - o, 2, o), layer[1])
			if i < 180:
				draw_rect(Rect2(0, i * 2, o, 2), layer[1])
				draw_rect(Rect2(640 - d, i * 2, d, 2), layer[1])


func _draw_shot(s: Dictionary) -> void:
	var way: Vector2 = (s.b - s.a).normalized()
	var side := way.orthogonal()
	var p: Vector2 = s.p
	var r: float = s.s
	match s.k:
		"arrow":
			draw_line(p - way * 20, p, Color("6a4218"), 2.0)
			draw_colored_polygon([p + way * 8, p + side * 4 - way * 2, p - side * 4 - way * 2], s.c[0])
			draw_colored_polygon([p - way * 17, p - way * 25 + side * 4, p - way * 22, p - way * 25 - side * 4], s.c[3])
		"ball":
			draw_colored_polygon([p + side * r, p - side * r, p - way * r * 4.5], Color(s.c[3], 0.65))
			draw_circle(p, r, s.c[3])
			draw_circle(p + way * r * 0.15, r * 0.75, s.c[2])
			draw_circle(p + way * r * 0.3, r * 0.45, s.c[0])
		"shard":
			draw_colored_polygon([p + way * r * 1.4, p + side * r * 0.45, p - way * r * 1.6, p - side * r * 0.45], s.c[1])
			draw_colored_polygon([p + way * r * 1.4, p + side * r * 0.45, p - way * r * 1.6], s.c[0])
		"spin":
			var turn := Vector2.from_angle(clock * 26)
			for arm in [turn, turn.rotated(1.9)]:
				draw_line(p, p + arm * r * 1.5, s.c[2], 5.0)
				draw_line(p, p + arm * r * 1.4, s.c[0], 2.5)
		_:
			draw_circle(p, r, s.c[1])
			draw_circle(p, r * 0.5, Color.WHITE)


## Ice closes around a wizard, then shatters.
func _draw_block(b: Dictionary) -> void:
	var grown := minf(b.t / 0.15, 1.0)
	var fade := clampf((b.life - b.t) / 0.35, 0, 1)
	for i in 9:
		var x := (i - 4) * 14.0
		var tall := (30.0 + (i * 17) % 23) * grown
		var foot: Vector2 = b.p + Vector2(x, 26)
		var tip := foot + Vector2(x * 0.18, -tall)
		draw_colored_polygon([foot + Vector2(-8, 0), tip, foot + Vector2(8, 0)], Color(0.56, 0.86, 1, 0.6 * fade))
		draw_colored_polygon([foot + Vector2(-8, 0), tip, foot + Vector2(-2, 0)], Color(0.95, 1, 1, 0.75 * fade))
