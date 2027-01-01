extends Control
## Now and then a tiny lizard scurries across the table. It means nothing.

const SKINS := [[Color("1f5a2c"), Color("5fbf4a"), Color("c8f08a")], [Color("7a3410"), Color("e08a30"), Color("ffe08a")],
	[Color("1a4a68"), Color("3fb0c8"), Color("c8fff0")]]
const LENGTH := 15.0

var fx: Control              # a big bang scares it
var wait := randf_range(12, 30)
var _path := Curve2D.new()
var _gone := 0.0             # how far along the path the nose is
var _rest := 0.0
var _next_rest := 0.0
var _fear := 0.0
var _stride := 0.0
var _skin: Array = SKINS[0]


func _ready() -> void:
	mouse_filter = MOUSE_FILTER_IGNORE


## Both ends lie underneath something, so it comes out of hiding and vanishes again.
func run(from: Vector2, to: Vector2) -> void:
	_path = Curve2D.new()
	var mid := Vector2(randf_range(190, 450), randf_range(180, 265))
	var way := (to - from).normalized() * 70
	_path.add_point(from, Vector2.ZERO, (mid - from) * 0.4 + way.orthogonal() * randf_range(-0.6, 0.6))
	_path.add_point(mid, -way, way)
	_path.add_point(to, (mid - to) * 0.4 + way.orthogonal() * randf_range(-0.6, 0.6))
	_gone = 0.0
	_rest = 0.0
	_fear = 0.0
	_next_rest = randf_range(110, 190)
	_skin = SKINS.pick_random()
	show()


func running() -> bool:
	return _path.point_count > 0


func stop() -> void:
	_path.clear_points()
	hide()


func _process(delta: float) -> void:
	if not running():
		return
	if fx.shake > 4.0:
		_fear = 2.0
		_rest = 0.0
	_fear = maxf(0.0, _fear - delta)
	if _rest > 0.0:
		_rest -= delta           # stop, look around, carry on
	else:
		var step := delta * (190.0 if _fear > 0.0 else 85.0)
		_gone += step
		_stride += step
		if _gone > _next_rest and _fear <= 0.0:
			_rest = randf_range(0.5, 1.4)
			_next_rest = _gone + randf_range(90, 200)
	if _gone > _path.get_baked_length() + LENGTH:
		stop()
	queue_redraw()


## A point on its back, `back` units behind the nose, swaying more towards the tail.
func _spine(back: float) -> Vector2:
	var here := _path.sample_baked(clampf(_gone - back, 0, _path.get_baked_length()))
	var ahead := _path.sample_baked(clampf(_gone - back + 1.5, 0.1, _path.get_baked_length()))
	var side := (ahead - here).normalized().orthogonal()
	return here + side * sin(_stride * 0.45 - back * 0.5) * (0.4 + back * 0.11)


func _dab(at: Vector2, size_: float, colour: Color) -> void:
	draw_rect(Rect2((at - Vector2.ONE * size_ / 2).snappedf(0.5), Vector2.ONE * size_), colour)


func _draw() -> void:
	if not running():
		return
	for pass_ in 3:      # shadow, dark outline, then the lizard itself
		var off := Vector2(1, 1.5) if pass_ == 0 else Vector2.ZERO
		var fat := 1.0 if pass_ == 1 else 0.0
		var colour: Color = [Color(0, 0, 0, 0.35), _skin[0], _skin[1]][pass_]
		for leg in 4:
			var back := 4.0 if leg < 2 else 8.5
			var hip := _spine(back)
			var way := (_spine(back - 1.5) - hip).normalized()
			var side := way.orthogonal() * (1 if leg % 2 else -1)
			var swing := sin(_stride * 0.9 + (PI if leg in [1, 2] else 0.0)) * 1.6
			var foot := hip + side * 3.4 + way * swing
			_dab(hip.lerp(foot, 0.55) + off, 1.0 + fat, colour)
			_dab(foot + off, 1.0 + fat, colour)
		var back := LENGTH
		while back >= 0.0:
			var wide := 2.5 if back < 2.5 else (1.5 if back < 3.5 else (3.0 if back < 9 else lerpf(2.0, 0.5, (back - 9) / 6)))
			_dab(_spine(back) + off, wide + fat, colour)
			back -= 0.5
	for i in 4:
		_dab(_spine(4.0 + i * 1.8), 1.0, _skin[2])
	var nose := _spine(1.0)
	var side := (_spine(0.0) - _spine(2.0)).normalized().orthogonal()
	_dab(nose + side * 1.1, 0.5, Color.BLACK)
	_dab(nose - side * 1.1, 0.5, Color.BLACK)
	if _rest > 0.0 and fmod(_rest, 0.5) < 0.12:      # tongue
		_dab(nose + (nose - _spine(3.0)).normalized() * 2.5, 1.0, Color("ff6a8a"))
