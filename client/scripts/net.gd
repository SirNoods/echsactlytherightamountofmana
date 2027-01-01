extends Node
## Newline-delimited JSON over TCP.

signal connected
signal disconnected(reason: String)
signal message(data: Dictionary)

var _peer: StreamPeerTCP
var _buffer := PackedByteArray()
var _was_connected := false


func open(host: String, port: int) -> void:
	close()
	_peer = StreamPeerTCP.new()
	if _peer.connect_to_host(host, port) != OK:
		_fail("Could not connect.")


func close() -> void:
	if _peer:
		_peer.disconnect_from_host()
	_peer = null
	_buffer.clear()
	_was_connected = false


func send(data: Dictionary) -> void:
	if _peer and _peer.get_status() == StreamPeerTCP.STATUS_CONNECTED:
		_peer.put_data((JSON.stringify(data) + "\n").to_utf8_buffer())


func _fail(reason: String) -> void:
	close()
	disconnected.emit(reason)


func _process(_delta: float) -> void:
	if not _peer:
		return
	_peer.poll()
	var status := _peer.get_status()
	if status == StreamPeerTCP.STATUS_CONNECTING:
		return
	if status != StreamPeerTCP.STATUS_CONNECTED:
		_fail("Connection lost." if _was_connected else "Could not connect.")
		return
	if not _was_connected:
		_was_connected = true
		connected.emit()
	var available := _peer.get_available_bytes()
	if available > 0:
		_buffer.append_array(_peer.get_data(available)[1])
	while true:
		var end := _buffer.find(10)
		if end < 0:
			break
		var line := _buffer.slice(0, end).get_string_from_utf8()
		_buffer = _buffer.slice(end + 1)
		var parsed: Variant = JSON.parse_string(line)
		if parsed is Dictionary:
			message.emit(_ints(parsed))
		if not _peer:
			return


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
