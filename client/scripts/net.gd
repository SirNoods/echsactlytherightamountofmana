extends Node
## JSON over a WebSocket, the one thing that browsers and desktops both speak.

signal connected
signal disconnected(reason: String)
signal message(data: Dictionary)
signal overslept        # a browser tab came back from the background with a pile of old news

const QUIET := 10.0     # the server says something every 3 seconds, or the connection is dead

var _peer: WebSocketPeer
var _was_connected := false
var _quiet := 0.0


func open(url: String) -> void:
	close()
	_peer = WebSocketPeer.new()
	# Browsers stop the game while its tab is in the background. Until then, messages pile up here.
	_peer.inbound_buffer_size = 1 << 22
	_peer.max_queued_packets = 1 << 14
	if _peer.connect_to_url(url) != OK:
		_fail("That is not a server address.")


func close() -> void:
	if _peer:
		_peer.close()
	_peer = null
	_was_connected = false
	_quiet = 0.0


func send(data: Dictionary) -> void:
	if _peer and _peer.get_ready_state() == WebSocketPeer.STATE_OPEN:
		_peer.send_text(JSON.stringify(data))


func _fail(reason: String) -> void:
	close()
	disconnected.emit(reason)


func _process(delta: float) -> void:
	if not _peer:
		return
	_peer.poll()
	# A frame that took ages (PC asleep, tab in the background) says nothing about the connection.
	_quiet += minf(delta, 0.5)
	if _peer.get_ready_state() == WebSocketPeer.STATE_OPEN and not _was_connected:
		_was_connected = true
		_quiet = 0.0
		connected.emit()
	# What the server said last still counts when it has hung up since.
	var news: Array[Dictionary] = []
	while _peer and _peer.get_available_packet_count() > 0:
		_quiet = 0.0
		var parsed: Variant = JSON.parse_string(_peer.get_packet().get_string_from_utf8())
		if parsed is Dictionary and parsed.get("t") != "ping":
			news.append(_ints(parsed))
	var states := news.filter(func(m): return m.get("t") == "state")
	if states.size() > 8:
		overslept.emit()
		news = news.filter(func(m): return m.get("t") != "state" or is_same(m, states[-1]))
	for m in news:
		message.emit(m)
		if not _peer:
			return
	if not _peer:
		return
	if _peer.get_ready_state() == WebSocketPeer.STATE_CLOSED:
		_fail("Connection lost." if _was_connected else "Could not connect.")
	elif _quiet > QUIET:
		_fail("Connection lost." if _was_connected else "The server does not answer.")


## JSON numbers arrive as floats; turn them back into ints so lookups match.
func _ints(v: Variant) -> Variant:
	if v is float:
		return int(v)
	if v is Array:
		return v.map(_ints)
	if v is Dictionary:
		for key in v:
			v[key] = _ints(v[key])
	return v
