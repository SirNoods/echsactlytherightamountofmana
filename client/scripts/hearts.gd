extends Control
## A row of ten hearts. Lost ones flash white before they go.

const Art := preload("res://scripts/art.gd")

var shown: Dictionary   # shared with main.gd: hp, ghost


func _process(_delta: float) -> void:
	queue_redraw()


func _draw() -> void:
	for i in 10:
		var hp: int = shown.hp
		var ghost: float = shown.ghost
		var tex: Texture2D = Art.tex("heart" if i < hp else ("heart_ghost" if i < ghost else "heart_empty"))
		var beat := 0
		if i < hp and hp <= 3:
			beat = int(fmod(Time.get_ticks_msec() / 220.0, 2.0))
		draw_texture(tex, Vector2(i * 8, -beat))
