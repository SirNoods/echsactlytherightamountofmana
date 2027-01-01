extends Control
## The shared mana pool: a heap of crystals that shrinks as people drink.
## One small crystal per mana. In a big pool, each large crystal stands for 50.

const Art := preload("res://scripts/art.gd")
const LAYERS := [20, 18, 16, 13, 11, 9, 6, 4, 2, 1]

var pool: Dictionary          # shared with main.gd: shown
var _slots: Array[Dictionary] = []


func _ready() -> void:
	mouse_filter = MOUSE_FILTER_IGNORE
	var dice := RandomNumberGenerator.new()
	dice.seed = 5
	for layer in LAYERS.size():
		var spots: Array = range(LAYERS[layer]).map(func(i): return i - (LAYERS[layer] - 1) / 2.0)
		spots.sort_custom(func(a, b): return absf(a) < absf(b))   # fill from the middle
		for s in spots:
			_slots.append({"p": Vector2(s * 6 + dice.randf_range(-1.5, 1.5), -layer * 5 + dice.randf_range(-1.5, 1.5)
				- absf(s) * 0.25), "k": dice.randi_range(0, 3), "row": layer})


func _process(_delta: float) -> void:
	queue_redraw()


func _draw() -> void:
	var left := roundi(pool.shown)
	var big := (left - 50) / 50 if left > 100 else 0
	var small := mini(left - big * 50, _slots.size())
	var now := Time.get_ticks_msec() / 1000.0
	for i in big:     # standing behind the heap
		var side := (i / 2 + 0.5) * (1 if i % 2 else -1)
		draw_texture(Art.tex("crystal_big"), Vector2(side * 9 - 7.5, -50 + absf(side) * 3))
	for i in range(small - 1, -1, -1):     # the top of the heap lies furthest back
		var s: Dictionary = _slots[i]
		var twinkle := maxf(0.0, sin(now * 1.7 + i * 2.4) - 0.93) * 9.0
		draw_texture(Art.tex("crystal_%d" % s.k), (s.p - Vector2(4.5, 13)).snappedf(0.5), Color(1 + twinkle, 1 + twinkle, 1 + twinkle))
