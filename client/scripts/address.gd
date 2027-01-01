## Where the server is and which lobby is meant: "https://example.com/?lobby=abc234".

## Reads what people type or paste. Gives {"base": "https://example.com/", "lobby": "abc234"}.
static func read(text: String) -> Dictionary:
	text = text.strip_edges()
	var lobby := ""
	var at := text.find("lobby=")
	if at >= 0:
		for c in text.substr(at + 6).to_lower():
			if not c in "abcdefghijklmnopqrstuvwxyz0123456789":
				break
			lobby += c
	var base := text.get_slice("#", 0).get_slice("?", 0)
	if base.ends_with("/index.html"):
		base = base.trim_suffix("index.html")
	if not "://" in base:
		var host := base.get_slice("/", 0)
		var name := host.get_slice(":", 0)
		if name == host and "." in name and not name.is_valid_ip_address():
			base = "https://" + base      # a domain is probably behind a proxy such as Caddy
		else:
			base = "http://" + (base if name != host else host + ":7777" + base.substr(host.length()))
	return {"base": base.trim_suffix("/") + "/", "lobby": lobby}


static func link(base: String, lobby: String) -> String:
	return base + "?lobby=" + lobby if lobby else base


## http becomes ws, https becomes wss.
static func socket(base: String) -> String:
	return "ws" + base.trim_prefix("http") + "ws"


## Does the link only make sense on this very PC?
static func is_local(base: String) -> bool:
	var host := base.get_slice("://", 1).get_slice("/", 0).get_slice(":", 0)
	return host == "localhost" or host.begins_with("127.")


static func in_browser() -> bool:
	return OS.has_feature("web")


## The address bar. Reloading the page after this leads back to the lobby.
static func page() -> String:
	return str(JavaScriptBridge.eval("location.href", true))


static func set_page(url: String) -> void:
	JavaScriptBridge.eval("history.replaceState(null, '', %s)" % JSON.stringify(url), true)


static func copy(text: String) -> void:
	if in_browser():
		JavaScriptBridge.eval("window.copied = false; navigator.clipboard?.writeText(%s).then(() => window.copied = true, () => {})"
			% JSON.stringify(text), true)
	else:
		DisplayServer.clipboard_set(text)


## Ask again for a moment: browsers take their time, and may refuse.
static func was_copied() -> bool:
	return not in_browser() or JavaScriptBridge.eval("window.copied", true) == true
