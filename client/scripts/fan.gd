extends Control
## Somebody else's hand: face down cards. Cards still in the air are not drawn yet.

const Art := preload("res://scripts/art.gd")

var seat: Dictionary    # shared with main.gd: cards
var room := 48.0


func _process(_delta: float) -> void:
	queue_redraw()


func _draw() -> void:
	var n: int = seat.cards
	var gap := minf(8.0, (room - 14) / maxf(1.0, n - 1))
	for i in n:
		var lift := absf(i - (n - 1) / 2.0) * 0.7
		draw_texture(Art.tex("cardback_small"), Vector2(i * gap, lift).snappedf(0.5))
