extends Object
## Builds a wizard picture from a "look": a dictionary of small numbers.

const Art := preload("res://scripts/art.gd")
const CELL := 64

const SKINS: Array[Color] = [Color("f6d0b0"), Color("e8b088"), Color("c98a5c"), Color("9c623e"),
	Color("6e4430"), Color("8cc862"), Color("78b4e0"), Color("b894e0")]
const HAIRS: Array[Color] = [Color("ece8e0"), Color("9c9cac"), Color("48404c"), Color("7a4a2c"),
	Color("c86e2c"), Color("ecc45c"), Color("e070a8"), Color("50b8a8")]
const CLOTHS: Array[Color] = [Color("8a4fc8"), Color("d0453a"), Color("3f7fe0"), Color("4aa858"),
	Color("e8a030"), Color("35b5ac"), Color("e070b0"), Color("9a9aac"), Color("4a4660"), Color("a06a3c")]

## Marks everything that belongs to a player. One for each of 8 wizards, and one to spare.
const COLOURS: Array[Color] = [Color("ff5c50"), Color("ff9c3c"), Color("f4e450"), Color("6cdc5c"),
	Color("40dcc8"), Color("5ca4ff"), Color("b880ff"), Color("ff88cc"), Color("e4e8f4")]

## What the designer offers: [key, label, choices]. Choices are names or colours.
const OPTIONS := [
	["hat", "Hat", ["Pointy", "Floppy", "Wide brim", "Hood", "Crown", "Mushroom", "Top hat", "None"]],
	["hat_colour", "Hat dye", CLOTHS],
	["hair", "Hair", ["Bald", "Short", "Long", "Curls", "Braids"]],
	["beard", "Beard", ["None", "Moustache", "Goatee", "Full", "Long", "Forked"]],
	["hair_colour", "Hair dye", HAIRS],
	["face", "Face", ["Calm", "Grumpy", "Jolly", "Glasses", "Eyepatch", "Arcane"]],
	["skin", "Skin", SKINS],
	["robe", "Robe", ["Belted", "Starry", "Royal", "Patchwork", "Furred", "Armoured"]],
	["robe_colour", "Robe dye", CLOTHS],
	["staff", "Staff", ["None", "Orb", "Crystal", "Crook", "Moon", "Broom"]],
	["pet", "Familiar", ["None", "Frog", "Cat", "Owl", "Slime", "Lizard"]],
	["colour", "Your colour", COLOURS],
]

## Back to front: [row in wizard_parts.png, look key for the column, look key for the dye].
const LAYERS := [[0, "hair", "hair_colour"], [1, "staff", ""], [2, "robe", "robe_colour"],
	[3, "", "skin"], [4, "face", ""], [5, "hair", "hair_colour"], [6, "beard", "hair_colour"],
	[7, "hat", "hat_colour"], [8, "pet", ""]]
const BLINK := 7

static var _parts: Image
static var _cache := {}


static func random_look() -> Dictionary:
	var look := {}
	for o in OPTIONS:
		look[o[0]] = randi() % o[2].size()
	return look


## Fill gaps and wrap anything out of range, so odd data can't break drawing.
static func tidy(look: Dictionary) -> Dictionary:
	var out := {}
	for o in OPTIONS:
		out[o[0]] = posmod(int(look.get(o[0], 0)), o[2].size())
	return out


static func tex(raw: Dictionary, blink := false) -> Texture2D:
	var look := tidy(raw)
	blink = blink and look.face <= 2
	var key := str(look.values()) + str(blink)
	if not _cache.has(key):
		if _cache.size() > 200:
			_cache.clear()
		_cache[key] = Art.half(_draw(look, blink))
	return _cache[key]


static func _draw(look: Dictionary, blink: bool) -> Image:
	if not _parts:
		var sheet: Texture2D = load("res://assets/wizard_parts.png")
		_parts = sheet.get_image()
		_parts.convert(Image.FORMAT_RGBA8)
	var out := Image.create_empty(CELL, CELL, false, Image.FORMAT_RGBA8)
	for layer in LAYERS:
		var row: int = layer[0]
		var columns: Array = [look[layer[1]]] if layer[1] else [0, 1]   # skin: head and hands
		if row == 4 and blink:
			columns = [BLINK]
		for column in columns:
			var part := _parts.get_region(Rect2i(column * CELL, row * CELL, CELL, CELL))
			if layer[2]:
				_dye(part, _shades(_dye_colour(layer[2], look)))
			out.blend_rect(part, Rect2i(0, 0, CELL, CELL), Vector2i.ZERO)
	return out


static func _dye_colour(key: String, look: Dictionary) -> Color:
	for o in OPTIONS:
		if o[0] == key:
			return o[2][look[key]]
	return Color.WHITE


## Dark to light, with cool shadows and warm highlights.
static func _shades(c: Color) -> Array[Color]:
	var night := Color("1c1038")
	var sun := Color("fff4d0")
	return [c.lerp(night, 0.72), c.lerp(night, 0.45), c.lerp(night, 0.18), c.lerp(sun, 0.08), c.lerp(sun, 0.45)]


## Plain greys 48, 96, 144, 192 and 240 are dye; every other colour is left alone.
static func _dye(part: Image, shades: Array[Color]) -> void:
	var data := part.get_data()
	for i in range(0, data.size(), 4):
		var g := data[i]
		if data[i + 3] and g == data[i + 1] and g == data[i + 2] and g % 48 == 0 and g > 0:
			var c := shades[g / 48 - 1]
			data[i] = c.r8
			data[i + 1] = c.g8
			data[i + 2] = c.b8
	part.set_data(CELL, CELL, false, Image.FORMAT_RGBA8, data)
