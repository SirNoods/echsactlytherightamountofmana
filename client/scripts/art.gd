extends Object
## Loads art drawn at twice the layout size, so one layout unit is two art pixels.

static var _cache := {}


static func tex(id: String) -> Texture2D:
	if not _cache.has(id):
		var path := "res://assets/%s.png" % id
		if not ResourceLoader.exists(path):
			path = "res://assets/potion.png"
		var source: Texture2D = load(path)
		_cache[id] = half(source.get_image())
	return _cache[id]


static func half(image: Image) -> ImageTexture:
	var t := ImageTexture.create_from_image(image)
	t.set_size_override(image.get_size() / 2)
	return t
