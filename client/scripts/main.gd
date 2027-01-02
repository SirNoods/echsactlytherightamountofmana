extends Control
## The client. It draws what the server sends, animates it and reports clicks.

const Art := preload("res://scripts/art.gd")
const Wizard := preload("res://scripts/wizard.gd")
const Designer := preload("res://scripts/designer.gd")
const Address := preload("res://scripts/address.gd")
const Net := preload("res://scripts/net.gd")
const Fx := preload("res://scripts/fx.gd")
const Hearts := preload("res://scripts/hearts.gd")
const Crystals := preload("res://scripts/crystals.gd")
const Fan := preload("res://scripts/fan.gd")
const Lizard := preload("res://scripts/lizard.gd")
const Spells := preload("res://scripts/spells.gd")
const Arrows := preload("res://scripts/arrows.gd")
const GAME_NAME := "Echsactlytherightamountofmana"
const INK := Color("f4f0e8")
const DARK := Color("2a1c14")
const GOLD := Color("ffd84a")
const GREY := Color("a29ab4")
const RED := Color("ff8a75")
const SILVER := Color("dfe3e8")
const LEAF := Color("9cff8c")
const KINDS := {"fire": Color("8c1f2c"), "ice": Color("0f6fb8"), "electric": Color("a88400"),
	"defensive": Color("565a62"), "supporting": Color("1f5a38"), "curse": Color("3a1f66"), "event": Color("14585c")}
const TEXT_SIZE := 13    # the font lines up with the art pixels at this size
const BIG := 18          # the prompt above your hand
const SMALLEST := 9       # long names shrink to this size before they are cut short
const MAX_NAME := 24     # the same number as in server.py
const DECK_POS := Vector2(186, 88)
const DISCARD_POS := Vector2(222, 88)   # where thrown away cards vanish
const POOL_POS := Vector2(320, 144)     # middle of the foot of the heap
const EVENT_POS := Vector2(386, 76)
const CAST_POS := Vector2(374, 68)      # the spell people are reacting to
const PROTOCOL := 3      # the same number as in server.py
const RETRY := 3.0       # seconds between attempts to get back into a match
const MAX_LAG := 1.8                    # seconds the show may trail behind the game
const CANDLES := [Vector2(156, 48), Vector2(484, 48)]

var net: Node
var fx: Control
var spells: Control
var lizard: Control
var defs := {}
var state := {}
var my_pid := 0
var selected := 0      # uid of the chosen hand card
var plan := {}         # the move being put together: card, fodder, targets, ...
var steps: Array[String] = []   # what the player still has to click for it

var backdrop: Control
var glows: Array[TextureRect] = []
var vignette: TextureRect
var screen: Control    # current screen, rebuilt on change
var shown := ""
var lobby_box: Control
var lobby_count := -1
var toast: Label
var login := {}        # name, password, base, lobby: what it takes to get back in
var offline: Control   # shown over the table while the connection is down
var offline_text: Label
var name_edit: LineEdit
var host_edit: LineEdit
var enter: Button
var pass_edit: LineEdit
var supply_box: SpinBox
var teams_box: CheckBox
var return_box: CheckBox
var confirm: Control
var confirm_title: Label
var confirm_text: Label
var confirm_yes: Button
var confirm_no: Button
var confirm_action: Callable
var rule_box: Control
var rule_edit: LineEdit
var born_edit: LineEdit
var react_box: SpinBox
var designer: Control
var look := {}
var born := []         # [year, month]

# Animation state that survives screen rebuilds.
var clock := 0.0
var last_fx := -1
var over_at := 0.0
var cast_from := Vector2.ZERO
var squash := 0.0
var seats := {}        # pid -> {hp, ghost, hold, flash}
var spots := {}        # pid -> {hand, things}: where cards fly to
var pool := {"shown": 0.0, "last": 0}
var pointer := Vector2.INF     # the mouse, while it is over this window
var hovered := 0       # uid of the raised hand card
var cast_card: Control
var cast_at := 0.0
var deal_wait := 0.0   # draws wait for what happens before them
var deal_from := Vector2.ZERO
var stage_free := 0.0  # when the running animations are done
var event_at := 0.0    # when a new event has taken its place
var last_strike := {}
var event_spot: Control
var log_open := false
var log_button: Button
var table: TextureRect
var card_at := {}      # uid -> {pos, delay}, and while a drawn card is shown: {t, from, slot, leave}
# Nodes to animate, replaced on every rebuild.
var cards: Array[Dictionary] = []
var panels := {}       # pid -> {node, wizard, base}
var pulses: Array[Control] = []
var letters: Array[Control] = []
var potion: TextureRect
var win_panel: Control
var timer_bar: ColorRect
var timer_text: Label
var main_text := ""     # what the main button says, and since when
var main_since := 0.0
var prompt_at := "right"   # right, left or centre. F2 switches it while we try them out
var timer_tick := 0    # the last second we beeped for
var alarm := Color("e2432f")    # what the edges of the screen glow in when you are needed
var window_n := 0      # the spell we are timing
var window_end := 0.0
var peeked := ""


func _ready() -> void:
	theme = _make_theme()
	RenderingServer.set_default_clear_color(Color("120d18"))
	net = Net.new()
	add_child(net)
	net.connected.connect(_on_connected)
	net.disconnected.connect(_on_disconnected)
	net.message.connect(_on_message)
	net.overslept.connect(func(): last_fx = -1)      # don't play minutes of animations at once

	backdrop = Control.new()
	backdrop.mouse_filter = MOUSE_FILTER_IGNORE
	add_child(backdrop)
	_sprite("backdrop", Vector2.ZERO, backdrop)
	table = _sprite("table", Vector2.ZERO, backdrop)
	table.hide()
	lizard = Lizard.new()
	backdrop.add_child(lizard)
	for spot in CANDLES:
		glows.append(_sprite("glow", spot - Vector2(80, 80), backdrop))
	vignette = _sprite("vignette", Vector2.ZERO, self)
	fx = Fx.new()
	spells = Spells.new()
	spells.fx = fx
	lizard.fx = fx
	add_child(spells)
	add_child(fx)

	toast = Label.new()
	toast.position = Vector2(4, 218)
	toast.size = Vector2(632, 12)
	toast.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	toast.add_theme_color_override("font_color", RED)
	toast.add_theme_color_override("font_shadow_color", Color("120d18"))
	toast.mouse_filter = MOUSE_FILTER_IGNORE
	add_child(toast)
	_make_confirm()
	_make_rule_box()
	_make_offline()

	designer = Designer.new()
	designer.main = self
	designer.visible = false
	add_child(designer)
	designer.done.connect(_on_look_chosen)

	_bring_old_settings()
	var saved := ConfigFile.new()
	if saved.load("user://settings.cfg") == OK:
		fx.muted = saved.get_value("last", "muted", false)
		spells.calm = saved.get_value("last", "calm", false)
		look = saved.get_value("last", "look", {})
	if look.is_empty():
		look = Wizard.random_look()
		_save("last", {"look": look})
	elif not look.has("colour"):      # saved before there were colours
		look.colour = randi() % Wizard.COLOURS.size()
		_save("last", {"look": look})
	_show_connect()


## The game used to be called Too Much Mana, and Godot names the settings folder after the game.
func _bring_old_settings() -> void:
	var old := OS.get_user_data_dir().get_base_dir().path_join("Too Much Mana/settings.cfg")
	if FileAccess.file_exists(old) and not FileAccess.file_exists("user://settings.cfg"):
		DirAccess.copy_absolute(old, "user://settings.cfg")


func _make_theme() -> Theme:
	var t := Theme.new()
	var font: FontFile = load("res://assets/jersey15.ttf")
	font.antialiasing = TextServer.FONT_ANTIALIASING_NONE
	font.hinting = TextServer.HINTING_NONE
	font.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_DISABLED
	t.default_font = font
	t.default_font_size = TEXT_SIZE
	for pair in [["normal", "btn"], ["hover", "btn_hover"], ["pressed", "btn_down"], ["disabled", "btn_off"]]:
		t.set_stylebox(pair[0], "Button", _skin(pair[1]))
		t.set_stylebox(pair[0], "CheckBox", StyleBoxEmpty.new())
	t.set_stylebox("hover_pressed", "CheckBox", StyleBoxEmpty.new())
	for ticked in [true, false]:      # the stock boxes vanish against the dark panels
		for off in ["", "_disabled"]:
			t.set_icon(("checked" if ticked else "unchecked") + off, "CheckBox", _tick_box(ticked, off != ""))
	t.set_stylebox("normal", "LineEdit", _skin("btn_down"))
	t.set_stylebox("focus", "LineEdit", StyleBoxEmpty.new())
	t.set_color("font_color", "Button", INK)
	t.set_color("font_color", "CheckBox", INK)
	var tip := StyleBoxFlat.new()
	tip.bg_color = Color("120d18")
	tip.border_color = GOLD
	tip.set_border_width_all(1)
	tip.set_content_margin_all(4)
	t.set_stylebox("panel", "TooltipPanel", tip)
	return t


func _tick_box(ticked: bool, off: bool) -> ImageTexture:
	var img := Image.create_empty(14, 14, false, Image.FORMAT_RGBA8)
	img.fill_rect(Rect2i(1, 1, 12, 12), GREY)
	img.fill_rect(Rect2i(2, 2, 10, 10), Color("120d18"))
	if ticked:
		img.fill_rect(Rect2i(4, 4, 6, 6), GREY if off else GOLD)
	return ImageTexture.create_from_image(img)


func _skin(id: String) -> StyleBoxTexture:
	var s := StyleBoxTexture.new()
	s.texture = Art.tex(id)
	s.set_texture_margin_all(4)
	s.set_content_margin_all(4)
	return s


# ---- small builders ----------------------------------------------------

func _new_screen(tag: String) -> void:
	if tag != shown:
		toast.text = ""
	shown = tag
	cards.clear()
	panels.clear()
	pulses.clear()
	letters.clear()
	potion = null
	win_panel = null
	timer_bar = null
	cast_card = null
	event_spot = null
	if tag != "table":
		spells.clear()
		lizard.stop()
	table.visible = tag == "table"
	for g in glows:
		g.visible = tag != "table"
	toast.position.y = {"connect": 300, "lobby": 340}.get(tag, 160)
	lobby_box = null
	lobby_count = -1
	if screen:
		remove_child(screen)
		screen.queue_free()
	screen = Control.new()
	screen.set_anchors_preset(PRESET_FULL_RECT)
	add_child(screen)
	move_child(screen, vignette.get_index() + 1)


func _label(text: String, rect: Rect2, colour := INK, centre := false, parent: Node = null) -> Label:
	var l := Label.new()
	l.text = text
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.clip_text = true
	l.position = rect.position
	l.size = rect.size
	l.mouse_filter = MOUSE_FILTER_IGNORE
	l.add_theme_color_override("font_color", colour)
	l.add_theme_constant_override("line_spacing", 0)
	if colour != DARK:
		l.add_theme_color_override("font_shadow_color", Color("120d18"))
	if centre:
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	(parent if parent else screen).add_child(l)
	return l


## How much room wrapped text takes, broken the way labels do it.
func _text_size(text: String, width: float, size: int) -> Vector2:
	return theme.default_font.get_multiline_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, width, size, -1,
		TextServer.BREAK_MANDATORY | TextServer.BREAK_WORD_BOUND | TextServer.BREAK_ADAPTIVE)


## Shrink a label's text until it fits its box. A box of one line never wraps.
## What is still too long at the smallest size ends in dots.
func _fit(l: Label, smallest := SMALLEST, largest := TEXT_SIZE) -> Label:
	var font := theme.default_font
	var one_line := l.size.y < font.get_height(largest) * 2
	if one_line:
		l.autowrap_mode = TextServer.AUTOWRAP_OFF
	l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	for size in range(largest, smallest - 1, -1):
		l.add_theme_font_size_override("font_size", size)
		var need := font.get_string_size(l.text, HORIZONTAL_ALIGNMENT_LEFT, -1, size) if one_line \
			else _text_size(l.text, l.size.x, size)
		if need.x <= l.size.x and (one_line or need.y <= l.size.y):
			break
	if one_line:      # smaller letters would otherwise stick to the top
		l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	return l


func _button(text: String, rect: Rect2, action: Callable, parent: Node = null, gold := false) -> Button:
	var b := Button.new()
	b.text = text
	b.focus_mode = FOCUS_NONE
	# Act on press: the screen may be rebuilt before the mouse is released.
	b.action_mode = BaseButton.ACTION_MODE_BUTTON_PRESS
	if gold:
		b.add_theme_stylebox_override("normal", _skin("btn_gold"))
		b.add_theme_stylebox_override("hover", _skin("btn_gold_hover"))
		for c in ["font_color", "font_hover_color", "font_pressed_color"]:
			b.add_theme_color_override(c, DARK)
	b.pressed.connect(func():
		fx.sound("click")
		action.call())
	(parent if parent else screen).add_child(b)
	b.position = rect.position
	b.size = rect.size   # after joining the tree, so the theme's font sets the minimum
	return b


func _sprite(id: String, pos: Vector2, parent: Node) -> TextureRect:
	var t := TextureRect.new()
	t.texture = Art.tex(id)
	t.position = pos
	t.mouse_filter = MOUSE_FILTER_IGNORE
	parent.add_child(t)
	return t


func _wizard(p: Dictionary, pos: Vector2, parent: Node, node: Control) -> TextureRect:
	var w := TextureRect.new()
	var worn: Dictionary = p.get("look", {})
	w.texture = Wizard.tex(worn)
	w.position = pos
	w.mouse_filter = MOUSE_FILTER_IGNORE
	parent.add_child(w)
	panels[p.pid] = {"node": node, "wizard": w, "base": pos, "open": w.texture, "shut": Wizard.tex(worn, true)}
	return w


func _panel(rect: Rect2, id := "panel", parent: Node = null) -> Panel:
	var p := Panel.new()
	p.position = rect.position
	p.size = rect.size
	p.add_theme_stylebox_override("panel", _skin(id))
	(parent if parent else screen).add_child(p)
	return p


## Big bobbing letters. A leading "Echs" (as in Echse, a lizard) turns into one.
func _title(text: String, y: float, size_mult: int) -> void:
	var font := theme.default_font
	var echse: TextureRect = null
	var room := 0.0
	if text.begins_with("Echs"):
		text = text.trim_prefix("Echs")
		echse = _sprite("echse", Vector2.ZERO, screen)
		echse.scale = Vector2.ONE * size_mult
		room = echse.texture.get_width() * size_mult + 2
	var x := 320 - (font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, TEXT_SIZE).x * size_mult + room) / 2.0
	if echse:
		# Its feet stand on the line the letters stand on.
		echse.position = Vector2(x, y + (font.get_ascent(TEXT_SIZE) - echse.texture.get_height() + 1) * size_mult)
		echse.set_meta("y", echse.position.y)
		letters.append(echse)
		x += room
	for ch in text:
		var l := Label.new()
		l.text = ch
		l.scale = Vector2.ONE * size_mult
		l.position = Vector2(x, y)
		l.set_meta("y", y)
		l.mouse_filter = MOUSE_FILTER_IGNORE
		l.add_theme_color_override("font_color", GOLD)
		l.add_theme_color_override("font_shadow_color", Color("7a2230"))
		screen.add_child(l)
		letters.append(l)
		x += font.get_string_size(ch, HORIZONTAL_ALIGNMENT_LEFT, -1, TEXT_SIZE).x * size_mult


func _make_confirm() -> void:
	confirm = ColorRect.new()
	confirm.color = Color(0.05, 0.03, 0.08, 0.7)
	confirm.set_anchors_preset(PRESET_FULL_RECT)
	confirm.visible = false
	add_child(confirm)
	var p := _panel(Rect2(190, 120, 260, 100), "panel_target", confirm)
	confirm_title = _label("", Rect2(8, 14, 244, 14), GOLD, true, p)
	confirm_text = _label("", Rect2(8, 32, 244, 28), INK, true, p)
	confirm_no = _button("", Rect2(20, 66, 100, 24), func(): confirm.hide(), p)
	confirm_yes = _button("", Rect2(140, 66, 100, 24), func():
		confirm.hide()
		confirm_action.call(), p, true)


func _ask(title: String, text: String, no: String, yes: String, action: Callable) -> void:
	confirm_no.text = no
	confirm_title.text = title
	_fit(confirm_title)
	confirm_text.text = text
	confirm_yes.text = yes
	confirm_action = action
	confirm.show()


func _ask_tap_out() -> void:
	_ask("Too much mana?", "You will be out of this game.", "Keep going", "I'm done",
		func(): net.send({"t": "tap_out"}))


func _make_offline() -> void:
	offline = ColorRect.new()
	offline.color = Color(0.05, 0.03, 0.08, 0.7)
	offline.set_anchors_preset(PRESET_FULL_RECT)
	offline.z_index = 5      # above the cards
	offline.visible = false
	add_child(offline)
	var p := _panel(Rect2(170, 120, 300, 100), "panel_target", offline)
	_label("Connection lost", Rect2(8, 14, 284, 14), GOLD, true, p)
	offline_text = _label("", Rect2(8, 32, 284, 28), INK, true, p)
	_button("Give up", Rect2(100, 66, 100, 24), func():
		net.close()
		_leave_table("You can still rejoin with the same name."), p)


func _make_rule_box() -> void:
	rule_box = ColorRect.new()
	rule_box.color = Color(0.05, 0.03, 0.08, 0.7)
	rule_box.set_anchors_preset(PRESET_FULL_RECT)
	rule_box.visible = false
	add_child(rule_box)
	var p := _panel(Rect2(130, 110, 380, 116), "panel_turn", rule_box)
	_label("Curse of Rules", Rect2(8, 10, 364, 14), GOLD, true, p)
	_label("Whoever breaks your rule loses 1 mana. You too!", Rect2(8, 26, 364, 14), INK, true, p)
	rule_edit = LineEdit.new()
	rule_edit.position = Vector2(20, 46)
	rule_edit.size = Vector2(340, 22)
	rule_edit.max_length = 60
	rule_edit.placeholder_text = "Drink with your left hand only"
	p.add_child(rule_edit)
	var done := func():
		if rule_edit.text.strip_edges() == "":
			return
		plan.text = rule_edit.text
		_step_done()
	rule_edit.text_submitted.connect(func(_t): done.call())
	_button("Cancel", Rect2(20, 78, 100, 24), _cancel, p)
	_button("Cast the curse", Rect2(220, 78, 140, 24), done, p, true)


func _say(text: String) -> void:
	toast.text = text
	await get_tree().create_timer(4.0).timeout
	if toast.text == text:
		toast.text = ""


func _save(section: String, values: Dictionary) -> void:
	var saved := ConfigFile.new()
	saved.load("user://settings.cfg")
	for key in values:
		saved.set_value(section, key, values[key])
	saved.save("user://settings.cfg")


# ---- connecting and lobby ----------------------------------------------

func _show_connect() -> void:
	confirm.hide()
	rule_box.hide()
	offline.hide()
	_new_screen("connect")
	_title(GAME_NAME, 42, 3)
	_label("v" + str(ProjectSettings.get_setting("application/config/version")), Rect2(8, 342, 160, 14))
	_panel(Rect2(122, 100, 268, 194))
	_panel(Rect2(398, 100, 120, 194))
	_wizard({"pid": 0, "look": look}, Vector2(410, 113), screen, screen)
	panels[0].wizard.scale = Vector2(3, 3)
	_button("Design wizard", Rect2(406, 230, 104, 24), _open_designer)
	var flashes := CheckBox.new()
	flashes.text = "Spell flashes"
	flashes.button_pressed = not spells.calm
	flashes.position = Vector2(402, 258)
	flashes.tooltip_text = "Untick it if bright flashes bother you.\nOnly changes what you see."
	flashes.toggled.connect(func(_on): _toggle_flashes())
	screen.add_child(flashes)
	# In a browser the server is the one the page came from.
	var fields := ["Name", "Server", "Password", "Born"]
	var edits := {}
	for i in fields.size():
		_label(fields[i], Rect2(138, 125 + i * 31, 60, 14))
		var e := LineEdit.new()
		e.position = Vector2(200, 119 + i * 31)
		e.size = Vector2(176, 22)
		screen.add_child(e)
		edits[fields[i]] = e
	name_edit = edits.Name
	host_edit = edits.Server
	pass_edit = edits.Password
	born_edit = edits.Born
	host_edit.placeholder_text = "address or lobby link"
	host_edit.tooltip_text = "Paste the link somebody sent you to join their lobby,\nor enter the address of a server to open a new one."
	pass_edit.secret = true
	pass_edit.tooltip_text = "Some servers only let you open a lobby with a password."
	born_edit.placeholder_text = "MM/YYYY"
	born_edit.max_length = 7
	born_edit.tooltip_text = "Some curses hit by age or birth month.\nOnly the server sees this."
	name_edit.max_length = MAX_NAME
	var saved := ConfigFile.new()
	saved.load("user://settings.cfg")
	name_edit.text = saved.get_value("last", "name", "Wizard")
	host_edit.text = saved.get_value("last", "server", "127.0.0.1")
	pass_edit.text = saved.get_value("last", "password", "")
	born_edit.text = saved.get_value("last", "born", "")
	if Address.in_browser():
		host_edit.text = Address.page()
		host_edit.editable = false
	enter = _button("", Rect2(200, 256, 176, 24), _enter, null, true)
	host_edit.text_changed.connect(func(_t): _sync_enter())
	_sync_enter()


## With a link you join a lobby, with just an address you open one.
func _sync_enter() -> void:
	var joining: bool = Address.read(host_edit.text).lobby != ""
	enter.text = "Join the lobby" if joining else "Open a lobby"
	pass_edit.editable = not joining
	pass_edit.placeholder_text = "not needed with a link" if joining else "if the server has one"


func _enter() -> void:
	if _born().is_empty():
		_say("Enter your birth month and year, like 04/1995. Some curses need it.")
		return
	_say("Connecting...")
	login = Address.read(host_edit.text)
	login.name = name_edit.text
	login.password = pass_edit.text
	born = _born()
	_save("last", {"name": login.name, "password": login.password, "born": born_edit.text,
		"server": host_edit.text.strip_edges()})
	net.open(Address.socket(login.base))


## [year, month], or empty if the box does not hold a sensible date.
func _born() -> Array:
	var parts := born_edit.text.strip_edges().split("/")
	if parts.size() != 2 or not parts[0].is_valid_int() or not parts[1].is_valid_int():
		return []
	var month := int(parts[0])
	var year := int(parts[1])
	return [year, month] if month >= 1 and month <= 12 and year >= 1900 and year <= 2100 else []


func _open_designer() -> void:
	designer.open(look)


func _on_look_chosen(chosen: Dictionary) -> void:
	look = chosen
	_save("last", {"look": look})
	if state.is_empty():
		var typed := [name_edit.text, host_edit.text, born_edit.text, pass_edit.text]
		_show_connect()
		name_edit.text = typed[0]
		host_edit.text = typed[1]
		born_edit.text = typed[2]
		pass_edit.text = typed[3]
		_sync_enter()
	else:
		net.send({"t": "look", "look": look})


func _token_key() -> String:
	return "%s %s" % [Address.link(login.base, login.lobby), login.name]


func _on_connected() -> void:
	var saved := ConfigFile.new()
	saved.load("user://settings.cfg")
	net.send({"t": "join", "protocol": PROTOCOL, "name": login.name, "password": login.password, "lobby": login.lobby,
		"look": look, "born": born, "token": saved.get_value("tokens", _token_key(), "")})


func _on_disconnected(reason: String) -> void:
	if state.is_empty():
		_leave_table(reason)
		return
	# We were in, so keep knocking until the server lets us back in.
	if not offline.visible:
		confirm.hide()
		rule_box.hide()
		designer.hide()
		offline_text.text = "Trying to get you back in..."
		offline.show()
	await get_tree().create_timer(RETRY).timeout
	if offline.visible:
		net.open(Address.socket(login.base))


func _leave_table(reason: String) -> void:
	state = {}
	_reset_choice()
	_show_connect()
	_say(reason)


func _on_message(msg: Dictionary) -> void:
	match msg.get("t"):
		"welcome":
			if msg.get("protocol") != PROTOCOL:
				net.close()
				_leave_table("The server runs a different version of the game.")
				return
			offline.hide()
			login.lobby = msg.lobby
			var link := Address.link(login.base, login.lobby)
			_save("last", {"server": link})      # the way back in after a crash
			if Address.in_browser():
				Address.set_page(link)
			my_pid = msg.pid
			defs = msg.defs
			last_fx = -1
			_save("tokens", {_token_key(): msg.token})
		"error":
			if state.is_empty() or offline.visible:   # refused at the door, e.g. game already running
				net.close()
				if msg.get("closed"):      # the link is dead, so offer a new lobby
					_save("last", {"server": login.base})
					if Address.in_browser():
						Address.set_page(login.base)
				_leave_table(msg.msg)
			else:
				_say(msg.msg)
		"replaced":
			net.close()
			_leave_table(msg.msg)
		"state":
			state = msg
			if state.phase == "lobby":
				last_fx = state.fx_n
				seats.clear()
				spots.clear()
				card_at.clear()
				over_at = 0.0
				stage_free = 0.0
				last_strike = {}
				_show_lobby()
			else:
				designer.hide()
				_sync_seats()
				_check_plan()
				var n: int = state.pending.n if state.pending else 0
				var fresh_spell := n != window_n
				if fresh_spell:
					main_since = clock      # a click meant for the last spell must not answer this one
					window_n = n
					window_end = clock + state.react + 1      # the server waits for the card to land
				if state.peek != "" and state.peek != peeked:
					_say("On top of the draw pile: " + defs[state.peek].name)
				peeked = state.peek
				var news: Array = []
				if last_fx >= 0:
					news = state.fx.filter(func(e): return e.n > last_fx)
				last_fx = state.fx_n
				if shown != "table":
					pool = {"shown": float(state.supply), "last": state.supply}
				_play_fx(news)
				if fresh_spell and _may_react():
					_later(clampf(cast_at - clock, 0.0, 3.0), _call_to_react.bind(n))
				_show_table()
				_move_things(news)


func _show_lobby() -> void:
	_reset_choice()
	confirm.hide()
	if shown != "lobby":
		_new_screen("lobby")
		_title("THE LOBBY", 16, 3)
		_panel(Rect2(60, 62, 250, 224))
		_button("Copy the link for your friends", Rect2(60, 316, 250, 24), _copy_link)
		_panel(Rect2(326, 62, 254, 192))
		_label("House rules", Rect2(340, 72, 90, 14), GOLD)
		_label("Mana pool", Rect2(340, 95, 90, 14))
		supply_box = SpinBox.new()
		supply_box.position = Vector2(470, 90)
		supply_box.size = Vector2(90, 22)
		supply_box.min_value = 70
		supply_box.max_value = 999
		supply_box.value = state.house.supply
		supply_box.custom_arrow_step = 10
		screen.add_child(supply_box)
		_label("For the whole table", Rect2(340, 119, 200, 14), GREY)
		_label("Seconds to jump in", Rect2(340, 143, 128, 14))
		react_box = SpinBox.new()
		react_box.position = Vector2(470, 138)
		react_box.size = Vector2(90, 22)
		react_box.max_value = 30
		react_box.value = state.house.react
		react_box.tooltip_text = "How long everyone who isn't being attacked can\nreact to a spell. 0 = only the target may react."
		screen.add_child(react_box)
		return_box = CheckBox.new()
		return_box.text = "Spent mana returns"
		return_box.button_pressed = state.house.return_mana
		return_box.position = Vector2(336, 162)
		screen.add_child(return_box)
		teams_box = CheckBox.new()
		teams_box.text = "Teams of two"
		teams_box.button_pressed = state.house.teams
		teams_box.position = Vector2(336, 184)
		screen.add_child(teams_box)
		for box in [supply_box, react_box]:
			box.value_changed.connect(func(_v): _send_house())
		for box in [return_box, teams_box]:
			box.toggled.connect(func(_on): _send_house())
		_button("Design wizard", Rect2(326, 262, 254, 28), _open_designer)
	if lobby_box:
		lobby_box.free()
		panels.clear()      # or wizards who left would still be animated
	lobby_box = Control.new()
	screen.add_child(lobby_box)
	_house_rules()
	for i: int in state.players.size():
		var p: Dictionary = state.players[i]
		var spot := _lobby_spot(i)
		_wizard(p, spot, lobby_box, lobby_box)
		_fit(_label(p.name, Rect2(spot + Vector2(0, -15), Vector2(112, 14)), _colour(p), false, lobby_box))
		var tag := ", ".join((["you"] if p.pid == my_pid else []) + (["host"] if p.pid == state.host else []))
		if tag:
			_label(tag, Rect2(spot + Vector2(38, 10), Vector2(74, 14)), GREY, false, lobby_box)
	_colour_picker()
	if state.players.size() > lobby_count and lobby_count >= 0:
		fx.sound("cast")
		fx.burst(_lobby_spot(state.players.size() - 1) + Vector2(16, 16), Fx.HEX, 26, 70, -20)
	lobby_count = state.players.size()


## The host sets the rules and starts. Everyone else watches them change.
func _house_rules() -> void:
	var mine: bool = state.host == my_pid
	supply_box.editable = mine
	react_box.editable = mine
	return_box.disabled = not mine
	teams_box.disabled = not mine
	if mine:
		_button("Start the duel", Rect2(340, 216, 226, 28), func():
			supply_box.apply()    # take a typed number even without Enter
			react_box.apply()
			net.send({"t": "start", "return_mana": return_box.button_pressed,
				"teams": teams_box.button_pressed, "react": int(react_box.value),
				"supply": int(supply_box.value)}), lobby_box, true)
		return
	_fit(_label("%s is the host and starts the duel." % _name_of(state.host), Rect2(336, 217, 234, 28), GREY, true, lobby_box))
	supply_box.set_value_no_signal(state.house.supply)
	react_box.set_value_no_signal(state.house.react)
	return_box.set_pressed_no_signal(state.house.return_mana)
	teams_box.set_pressed_no_signal(state.house.teams)


func _send_house() -> void:
	if not state.is_empty() and state.phase == "lobby" and state.host == my_pid:
		net.send({"t": "house", "return_mana": return_box.button_pressed, "teams": teams_box.button_pressed,
			"react": int(react_box.value), "supply": int(supply_box.value)})


func _copy_link() -> void:
	var link := Address.link(login.base, login.lobby)
	Address.copy(link)
	for i in 20:
		if Address.was_copied():
			break
		await get_tree().create_timer(0.1).timeout
	if not Address.was_copied():
		_say("Copy the link from the address bar of your browser.")
	elif Address.is_local(login.base):
		_say("Copied, but it only works on this PC. Connect with the server's own address first.")
	else:
		_say("Copied: " + link)


## Your colour, one click away, and a word of warning when somebody else wears it too.
func _colour_picker() -> void:
	var wearers := {}      # colour number -> names
	var mine := -1
	for p in state.players:
		if p.look.has("colour"):
			var n: int = posmod(p.look.colour, Wizard.COLOURS.size())
			wearers.get_or_add(n, []).append(p.name)
			if p.pid == my_pid:
				mine = n
	_label("Your colour", Rect2(330, 299, 64, 14), GREY, false, lobby_box)
	for n in Wizard.COLOURS.size():
		var b := _button("", Rect2(397 + n * 20.5, 297, 17, 17), func():
			look.colour = n
			_on_look_chosen(look), lobby_box)
		var box := StyleBoxFlat.new()
		box.bg_color = Wizard.COLOURS[n] if n == mine or not wearers.has(n) else Wizard.COLOURS[n].darkened(0.65)
		box.border_color = INK if n == mine else Color("120d18")
		box.set_border_width_all(2 if n == mine else 1)
		box.anti_aliasing = false
		for style in ["normal", "hover", "pressed"]:
			b.add_theme_stylebox_override(style, box)
		if wearers.has(n):
			b.tooltip_text = _wrap("Worn by " + ", ".join(wearers[n]))
	var clashes := []
	for n in wearers:
		if wearers[n].size() > 1:
			clashes.append(" + ".join(wearers[n]))
	if clashes:
		_fit(_label("Same colour: " + ", ".join(clashes), Rect2(60, 288, 258, 28), RED, false, lobby_box))


func _colour(p: Dictionary) -> Color:
	return Wizard.COLOURS[posmod(p.look.get("colour", p.pid), Wizard.COLOURS.size())]


func _lobby_spot(i: int) -> Vector2:
	return Vector2(72 + (i % 2) * 118, 87 + (i / 2) * 50)


# ---- reacting to what happened ------------------------------------------

func _sync_seats() -> void:
	for p in state.players:
		if not seats.has(p.pid):
			seats[p.pid] = {"hp": p.health, "ghost": float(p.health), "hold": 0.0, "flash": 0.0,
				"cards": 0, "had": 0, "worth": 0}


func _later(secs: float, action: Callable) -> void:
	if secs <= 0.0:
		action.call()
	else:
		get_tree().create_timer(secs).timeout.connect(action)


func _centre(pid: int) -> Vector2:
	if panels.has(pid) and is_instance_valid(panels[pid].node):
		var node: Control = panels[pid].node
		return node.position + node.size / 2
	return Vector2(320, 100)


## Tell the news one after the other. Drinks never wait. The rest queues behind what is still
## playing, but never for long, so the table can't fall behind the game.
func _play_fx(events: Array) -> void:
	var wait := clampf(stage_free - clock, 0.0, MAX_LAG)
	var begin := wait
	var shown_now := ""     # a card already lying in the middle when its spell goes off
	var struck := []        # wizards the current spell reaches without a separate missile
	deal_wait = wait
	deal_from = DECK_POS + Vector2(15, 21)
	for e in events:
		match e.k:
			"play":
				var held: bool = state.pending and state.pending.card == e.card and state.pending.caster == e.pid
				var from := cast_from if e.pid == my_pid else Vector2.ZERO
				if e.pid == my_pid:
					cast_from = Vector2.ZERO
					if defs[e.card].has("capture"):
						deal_from = DISCARD_POS + Vector2(16, 21)
				_later(wait, _fly_card.bind(e.card, e.pid, held, from))
				if held:
					cast_at = clock + wait + 1.2
				shown_now = e.card
				wait += 0.85
			"strike":
				var origin := Vector2(320, 123)
				if e.card == "":
					origin = Vector2.ZERO      # a redirected spell comes from whoever sent it
				elif e.card != shown_now:
					origin = CAST_POS + Vector2(42, 61)
					wait = maxf(wait, cast_at - clock)
					_discharge(e.card, wait, spells.lead(e.card))
				_later(wait, _strike.bind(e, origin))
				struck = e.targets
				last_strike = e
				wait += spells.lead(e.card)
			"event":
				_later(wait, _reveal_event.bind(e.card))
				event_at = clock + wait + 1.5
				wait += 1.7
			"turn":
				if state.phase == "playing":
					_later(wait, _announce_turn.bind(e.pid))
					wait += 1.2 if e.pid == my_pid else 0.7
			"drink":
				_on_drink(e.pid, e.amount)
			"hit":
				if e.pid in struck:
					_hold(e.pid, wait)
					_later(wait, _hurt.bind(e.pid, e.amount, fx.palette(e.element), "drain" if e.element == "curse" else e.element))
					wait += 0.06
				else:
					_hold(e.pid, wait + 0.5)
					_later(wait, _launch.bind(e))
			"heal":
				_hold(e.pid, wait)
				_later(wait, _effect.bind(e.pid, "+%d" % e.amount, Color("9cff8c"), Fx.LEAF, "heal"))
			"drain":
				_later(wait + 0.3, _effect.bind(e.pid, "-%d mana" % e.amount, Color("d890ff"), Fx.HEX, "drain"))
			"shield":
				_later(wait, _on_shield.bind(e.pid))
			"note":
				var tones := {"ice": Fx.ICE, "volt": Fx.VOLT, "mana": Fx.MANA}
				_later(wait, _effect.bind(e.pid, e.text, Color("8fdcff") if e.tone in ["ice", "mana"] else GOLD,
					tones.get(e.tone, Fx.HEX), "ice" if e.tone == "ice" else "cast"))
				wait += 0.3
				if e.text == "STOLEN" and e.pid != my_pid and spots.has(e.pid):
					deal_from = spots[e.pid].hand
				elif e.text == "SWAPPED" and not last_strike.is_empty():
					var other: int = last_strike.pid if e.pid == my_pid else e.pid
					if spots.has(other):
						deal_from = spots[other].hand
			"shuffle":
				_later(wait, _shuffle_deck.bind(e.amount))
				wait += 1.3
			"fizzle":
				_later(wait, func():
					fx.sound("fire")
					fx.shake = 5.0
					fx.float_text(Vector2(320, 110), "ANNIHILATED", Color("ff6a55"), 3)
					fx.burst(Vector2(320, 120), Fx.FIRE, 80, 190))
			"bleed":
				_hold(e.pid, wait)
				_later(wait, _hurt.bind(e.pid, e.amount, Fx.BLOOD, "hurt"))
			"out":
				seats[e.pid].falls = clock + wait + 0.5
				_later(wait + 0.5, func():
					seats.get(e.pid, {}).falls = 0.0
					fx.sound("out")
					fx.shake = 7.0
					fx.burst(_centre(e.pid), Fx.HEX, 90, 170, 60)
					if shown == "table":
						_show_table())
			"win":
				over_at = clock + wait + 1.6
				_later(wait + 1.6, fx.sound.bind("win"))
	deal_wait = minf(wait, 4.0)
	if wait > begin:
		stage_free = clock + wait + 0.2


func _announce_turn(pid: int) -> void:
	if state.get("turn", 0) != pid:
		return      # over already
	var p := _player(pid)
	var mine := pid == my_pid
	if mine:
		fx.sound("turn")
		_nudge()
	fx.turn("YOUR TURN" if mine else "%s'S TURN" % p.name.to_upper(), GOLD if mine else _colour(p),
		Wizard.tex(p.look), 1.0 if mine else 0.6)


## Make sure nobody misses that the table waits for them.
func _call_to_react(n: int) -> void:
	if state.is_empty() or n != window_n or not _may_react():
		return
	fx.sound("turn")
	fx.banner("DEFEND YOURSELF!" if _damage_to(my_pid) else "REACT?", RED if _damage_to(my_pid) else GOLD, 3, 0.5)
	_nudge()


## Flash in the taskbar of anyone who is looking at another window.
func _nudge() -> void:
	if not DisplayServer.window_is_focused():
		DisplayServer.window_request_attention()


## Still standing, as far as the audience has seen?
func _stands(p: Dictionary) -> bool:
	return p.alive or clock < seats[p.pid].get("falls", 0.0) - 0.01


func _strike(e: Dictionary, origin: Vector2) -> void:
	if shown != "table":
		return
	var caster := _centre(e.pid)
	spells.cast(e.card, e.element, origin if origin != Vector2.ZERO else caster, caster, e.targets.map(_centre))


## The spell that waited beside the pool trembles, goes off and is gone.
func _discharge(id: String, wait: float, lead: float) -> void:
	var c := _card_visual(id, fx)
	fx.move_child(c, 0)
	c.pivot_offset = Vector2(42, 61)
	c.position = CAST_POS
	c.visible = clock >= cast_at
	var tremble := func(k: float):
		c.visible = true
		c.position = CAST_POS + Vector2(randf_range(-2, 2), randf_range(-2, 2)) * k
		c.scale = Vector2.ONE * (1.0 + 0.12 * k)
		c.modulate = Color(1 + k * 0.7, 1 + k * 0.6, 1 + k * 0.5)
	var t := c.create_tween()
	t.tween_interval(wait + 0.001)
	t.tween_method(tremble, 0.0, 1.0, maxf(0.25, lead * 0.6))
	t.tween_property(c, "scale", Vector2.ZERO, 0.2).set_ease(Tween.EASE_IN).set_trans(Tween.TRANS_BACK)
	t.parallel().tween_property(c, "modulate:a", 0.0, 0.2)
	t.tween_callback(c.queue_free)


## An event is turned over in the middle of the table before it takes its place.
func _reveal_event(id: String) -> void:
	fx.sound("draw")
	var c := _card_visual(id, fx)
	fx.move_child(c, 0)
	c.pivot_offset = Vector2(42, 61)
	_turn_over(c, 0.0)
	var from := DECK_POS + Vector2(15, 21) - Vector2(42, 61)
	var come := func(k: float):
		c.position = (from.lerp(Vector2(278, 62), k) - Vector2(0, sin(k * PI) * 26)).snappedf(0.5)
		c.scale = Vector2.ONE * lerpf(0.36, 1.2, k)
	var turn := func(k: float):
		_turn_over(c, k)
		c.scale.x *= 1.2
	var t := c.create_tween()
	t.tween_method(come, 0.0, 1.0, 0.35).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_CUBIC)
	t.tween_method(turn, 0.0, 1.0, 0.25)
	t.tween_callback(func():
		fx.sound("event")
		fx.banner(defs[id].name.to_upper(), Color("7ff0e4"))
		fx.burst(Vector2(320, 123), Fx.MANA, 50, 150, 0)
		if defs[id].has("storm"):
			spells.storm(defs[id].storm))
	t.tween_interval(0.65)
	t.tween_property(c, "position", EVENT_POS + Vector2(38, 41) - Vector2(42, 61), 0.25).set_ease(Tween.EASE_IN)
	t.parallel().tween_property(c, "scale", Vector2.ONE * 0.6, 0.25)
	t.tween_callback(c.queue_free)


## Turn a card from its back (0) to its face (1).
func _turn_over(c: Control, k: float) -> void:
	var back: TextureRect = c.get_node_or_null("back")
	if back == null:
		back = _sprite("cardback", Vector2.ZERO, c)
		back.name = "back"
		back.scale = c.size / back.texture.get_size()
	back.visible = k < 0.5
	c.scale.x = maxf(0.04, absf(cos(k * PI)))


func _hold(pid: int, secs: float) -> void:
	seats[pid].hold = clock + secs


func _on_drink(pid: int, amount: int) -> void:
	fx.sound("drink")
	fx.float_text(_centre(pid), "+%d" % amount, Color("8fdcff"), 1)
	fx.burst(_centre(pid), Fx.MANA, 8, 50, -60)
	if pid == my_pid:
		squash = 1.0
		fx.burst(Vector2(544, 312), Fx.MANA, 12, 60, -80)


func _on_shield(pid: int) -> void:
	fx.sound("shield")
	fx.float_text(_centre(pid), "SHIELD", SILVER)
	var c := _centre(pid)
	for i in 40:
		var way := Vector2.from_angle(i * TAU / 40)
		fx.bit(c + way * Vector2(46, 34), way * 24, Fx.SILVER, 0.6)


func _effect(pid: int, text: String, colour: Color, palette: Array, snd: String) -> void:
	fx.sound(snd)
	fx.float_text(_centre(pid), text, colour)
	fx.burst(_centre(pid), palette, 34, 70, -70)


## Damage that arrives late, long after its spell went off.
func _launch(e: Dictionary) -> void:
	if e.element != "curse":
		spells.cast("", e.element, _centre(e.caster), _centre(e.caster), [_centre(e.pid)])
	_later(0.5, _hurt.bind(e.pid, e.amount, fx.palette(e.element), "drain" if e.element == "curse" else e.element))


func _hurt(pid: int, amount: int, palette: Array, snd: String) -> void:
	fx.sound(snd)
	fx.burst(_centre(pid), palette, 20 + amount * 12, 130)
	if amount <= 0:
		fx.float_text(_centre(pid), "BLOCKED", SILVER)
		return
	fx.float_text(_centre(pid), "-%d" % amount, Color("ff6a55"), 3)
	fx.shake = maxf(fx.shake, 2.0 + amount * 1.5)
	if seats.has(pid):
		seats[pid].flash = 1.0


## Show a played card to the whole table.
func _fly_card(id: String, pid: int, held: bool, from: Vector2) -> void:
	fx.sound("cast")
	var c := _card_visual(id, fx)
	fx.move_child(c, 0)
	c.pivot_offset = Vector2(42, 61)
	c.position = from
	if from == Vector2.ZERO:
		c.position = _centre(pid) - Vector2(42, 61)
		c.scale = Vector2.ONE * 0.3
	# Where it comes to rest: in front of its owner, next to the pool while people react, or discarded.
	var stays: bool = defs[id].type == "artefact" or defs[id].has("sips")
	var rest: Vector2 = spots[pid].things if stays and spots.has(pid) else DISCARD_POS + Vector2(16, 21)
	var t := c.create_tween()
	t.tween_property(c, "position", Vector2(278, 62), 0.35).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_BACK)
	t.parallel().tween_property(c, "scale", Vector2.ONE * 1.35, 0.35).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_CUBIC)
	# Slam it down.
	t.tween_property(c, "scale", Vector2.ONE, 0.12).set_ease(Tween.EASE_IN).set_trans(Tween.TRANS_QUAD)
	t.tween_callback(func():
		fx.shake = maxf(fx.shake, 2.5)
		fx.burst(Vector2(320, 123), _spell_colours(id), 45, 150, 0))
	t.tween_interval(0.45)
	if held:
		t.tween_property(c, "position", CAST_POS, 0.28).set_ease(Tween.EASE_IN_OUT).set_trans(Tween.TRANS_CUBIC)
	else:
		t.tween_property(c, "position", rest - Vector2(42, 61), 0.35).set_ease(Tween.EASE_IN).set_trans(Tween.TRANS_QUAD)
		t.parallel().tween_property(c, "scale", Vector2.ONE * 0.25, 0.35)
		if not stays:
			t.tween_callback(_vanish)
	t.tween_callback(c.queue_free)


func _spell_colours(id: String) -> Array:
	var d: Dictionary = defs[id]
	return {"artefact": Fx.PARTY, "supporting": Fx.LEAF, "defensive": Fx.SILVER, "curse": Fx.HEX}.get(d.type,
		fx.palette(d.get("element", "")))


func _process(delta: float) -> void:
	clock += delta
	var jolt := Vector2.ZERO
	if fx.shake > 0.0:
		jolt = Vector2(randf_range(-1, 1), randf_range(-1, 1)) * fx.shake
	screen.position = jolt.snappedf(0.5)
	screen.visible = not designer.visible
	backdrop.position = (jolt * 0.5).snappedf(0.5)

	# Candles and drifting motes.
	for i in glows.size():
		glows[i].modulate.a = 0.75 + 0.15 * sin(clock * 7.0 + i * 2) + randf() * 0.08
		var spot: Vector2 = CANDLES[i] + backdrop.position
		if _flames_visible() and randf() < delta * 50:
			fx.bit(spot + Vector2(randf_range(-2, 2), 2), Vector2(randf_range(-3, 3), -22), Fx.FIRE, 0.45)
	if randf() < delta * 5:
		fx.bit(Vector2(randf() * 640, 366), Vector2(randf_range(-6, 6), -randf_range(14, 34)), Fx.HEX, 6.0)

	for l in letters:
		l.position.y = l.get_meta("y") + roundf(sin(clock * 2.5 + l.position.x * 0.02) * 3)
	for pid in panels:
		var view: Dictionary = panels[pid]
		var blink := fmod(clock + pid * 1.7, 4.3) < 0.13
		view.wizard.texture = view.shut if blink else view.open
	for p in pulses:
		p.modulate.a = 0.8 + 0.2 * sin(clock * 6.0)

	var danger := 0.0
	if not state.is_empty() and state.phase != "lobby":
		danger = _animate_table(delta)
	vignette.modulate = Color("120d18").lerp(alarm, danger)
	vignette.modulate.a = 0.85


## A card you just drew: from the pile to the table, over, and after a moment into your hand.
func _show_drawn(node: Control, at: Dictionary, delta: float) -> void:
	var before: float = at.t
	at.t += delta
	node.mouse_filter = MOUSE_FILTER_IGNORE
	node.z_index = 3
	node.pivot_offset = Vector2(42, 61)
	var come := clampf(at.t / 0.4, 0, 1)
	come = 1 - pow(1 - come, 3)
	at.pos = at.from.lerp(at.slot, come) - Vector2(0, sin(come * PI) * 24)
	node.scale = Vector2.ONE
	_turn_over(node, clampf((at.t - 0.4) / 0.25, 0, 1))
	node.scale *= lerpf(0.36, 1.0, come) * (1 + 0.1 * maxf(0, 1 - absf(at.t - 0.62) * 5))
	node.position = at.pos.snappedf(0.5)
	if before < 0.62 and at.t >= 0.62:
		fx.sound("click")
		fx.burst(at.slot + Vector2(42, 61), Fx.PARTY, 14, 80, 0)
	if at.t >= at.leave:
		_take_up(node, at)


func _take_up(node: Control, at: Dictionary) -> void:
	at.erase("t")
	node.mouse_filter = MOUSE_FILTER_STOP
	node.z_index = 0
	node.scale = Vector2.ONE
	if node.has_node("back"):
		node.get_node("back").hide()


## Asking the system where the mouse is can give a place in somebody else's window,
## so remember what our own window was told.
func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_MOUSE_EXIT:
		pointer = Vector2.INF


func _input(event: InputEvent) -> void:
	if event is InputEventMouse:
		pointer = make_input_local(event).position
	# In a hurry? A click anywhere takes the drawn cards straight into the hand.
	if event is InputEventMouseButton and event.pressed and shown == "table":
		for c in cards:
			var at: Dictionary = card_at[c.uid]
			if at.has("t"):
				if at.delay > 0.0:
					at.delay = 0.0
					at.pos = at.from
				_take_up(c.node, at)


## From underneath one seat (or the potion) to underneath another.
func _send_lizard() -> void:
	lizard.wait = randf_range(35, 80)
	var holes := [Vector2(575, 317)]
	for pid in panels:
		holes.append(_centre(pid))
	holes.shuffle()
	lizard.run(holes[0], holes[1])


func _card_under_mouse() -> int:
	if confirm.visible or rule_box.visible or designer.visible or offline.visible:
		return 0
	var found := 0
	for c in cards:
		var box := Rect2(card_at[c.uid].pos, Vector2(84, 124))
		if card_at[c.uid].delay <= 0.0 and not card_at[c.uid].has("t") and box.has_point(pointer):
			if c.uid == hovered:
				return hovered      # the raised card keeps the mouse
			found = c.uid           # otherwise the one lying on top
	return found


func _flames_visible() -> bool:
	if designer.visible or confirm.visible or rule_box.visible:
		return false
	return shown != "table"


func _animate_table(delta: float) -> float:
	for p in state.players:
		var seat: Dictionary = seats[p.pid]
		if clock >= seat.hold:
			seat.hp = p.health
		seat.ghost = move_toward(maxf(seat.ghost, seat.hp), seat.hp, delta * 5.0)
		seat.flash = move_toward(seat.flash, 0.0, delta * 3.0)
		if not panels.has(p.pid):
			continue
		var view: Dictionary = panels[p.pid]
		var flash: float = seat.flash
		view.node.modulate = Color(1, 1 - flash * 0.4, 1 - flash * 0.4) if spells.calm \
			else Color(1 + flash * 2, 1 + flash, 1 + flash)
		var bob := Vector2.ZERO
		if p.alive and state.turn == p.pid:
			bob.y = -snappedf(absf(sin(clock * 5.0)) * 3, 0.5)
		elif _stands(p):
			bob.y = -snappedf(sin(clock * 2.0 + p.pid) * 0.5 + 0.5, 0.5)
		if flash > 0.0:
			bob.x = roundf(sin(clock * 60.0) * 3 * flash)
		view.wizard.position = view.base + bob

	if not lizard.running():
		lizard.wait -= delta
		if lizard.wait <= 0.0:
			_send_lizard()

	hovered = _card_under_mouse()
	for c in cards:
		var at: Dictionary = card_at[c.uid]
		if at.delay > 0.0:
			at.delay -= delta
			c.node.visible = false
			if at.delay <= 0.0:
				fx.sound("draw")
			continue
		c.node.visible = true
		if at.has("t"):
			_show_drawn(c.node, at, delta)
			continue
		var goal: Vector2 = c.base
		if c.uid in [hovered, selected, plan.get("card", 0)] or c.uid in plan.get("fodder", []):
			goal.y = 236
		if c.node.has_node("note"):      # a raised card shows all of its text
			c.node.get_node("note").visible = goal.y == c.base.y
		at.pos = at.pos.lerp(goal, 1.0 - exp(-14.0 * delta))
		c.node.position = at.pos.snappedf(0.5)
		c.node.z_index = 2 if c.uid == hovered else (1 if goal.y < c.base.y else 0)
	pool.shown = move_toward(pool.shown, state.supply, delta * maxf(12.0, absf(pool.shown - state.supply) * 3))
	if cast_card:
		cast_card.visible = clock >= cast_at
	if event_spot:
		event_spot.visible = clock >= event_at
	spells.weather = defs[state.event.id].get("storm", "") if state.event and clock >= event_at else ""

	if potion:
		squash = move_toward(squash, 0.0, delta * 4.0)
		var wob := sin(squash * PI * 3) * squash * 0.25
		potion.scale = Vector2(1 + wob, 1 - wob)
	if timer_bar:
		_tick()
	if win_panel:
		win_panel.visible = clock >= over_at
		if win_panel.visible and randf() < delta * 40:
			fx.bit(Vector2(randf() * 640, -4), Vector2(randf_range(-20, 20), 40), Fx.PARTY, 4.0, 30)

	var me := _me()
	alarm = Color("e2432f")
	if me.is_empty() or not me.alive or state.phase != "playing":
		return 0.0
	var pend: Variant = state.pending
	if pend and my_pid in pend.watching:
		alarm = GOLD
		return 0.4 + 0.2 * sin(clock * 6.0)
	if me.debt > 0 or state.bill or (pend and my_pid in pend.waiting):
		return 0.6 + 0.3 * sin(clock * 6.0)
	return 0.35 + 0.1 * sin(clock * 4.0) if me.health <= 3 else 0.0


## The time left to react runs down, turns red and beeps for the last three seconds.
func _tick() -> void:
	var left := clampf(window_end - clock, 0.0, state.react)
	timer_bar.size.x = timer_bar.get_meta("wide") * left / maxf(1.0, state.react)
	timer_bar.color = RED if left <= 3.0 else GOLD
	timer_text.text = "%ds" % ceili(left)
	timer_text.add_theme_color_override("font_color", timer_bar.color)
	if ceili(left) != timer_tick:
		timer_tick = ceili(left)
		if timer_tick in [1, 2, 3] and _may_react():
			fx.sound("click")


# ---- the table ----------------------------------------------------------

func _player(pid: int) -> Dictionary:
	for p in state.players:
		if p.pid == pid:
			return p
	return {}


func _me() -> Dictionary:
	return _player(my_pid)


func _card_in_hand(uid: int) -> Dictionary:
	for c in state.hand:
		if c.uid == uid:
			return c
	return {}


func _reset_choice() -> void:
	selected = 0
	plan = {}
	steps.clear()
	rule_box.hide()


## Drop a half-made move that the new state has overtaken.
func _check_plan() -> void:
	if plan.is_empty():
		return
	var now: int = state.pending.n if state.pending else 0
	var gone: bool = plan.has("card") and _card_in_hand(plan.card).is_empty()
	if gone or plan.n != now and (plan.n > 0 or not plan.anytime) or state.phase != "playing":
		_reset_choice()


func _step() -> String:
	return steps[0].get_slice(":", 0) if steps else ""


func _cost(d: Dictionary) -> int:
	var storm: String = defs[state.event.id].get("storm", "") if state.event else ""
	return d.get("cost", 0) + (1 if storm != "" and d.get("element", "") == storm else 0)


## Capture and Annihilation work even when there is nothing to defend against.
func _anytime(d: Dictionary) -> bool:
	return d.has("capture") or d.has("annihilate")


func _damage_to(pid: int) -> int:
	if state.pending:
		for hit in state.pending.damage:
			if hit.pid == pid:
				return hit.amount
	return 0


func _may_react() -> bool:
	return state.pending and (my_pid in state.pending.waiting or my_pid in state.pending.watching)


func _can_chain(d: Dictionary) -> bool:
	var pend: Variant = state.pending
	return pend and d.has("chain") and pend.card != "" and defs[pend.card].has("chain") \
		and pend.targets == [my_pid] and my_pid in pend.waiting


## Can the player click this wizard in the current step?
func _is_goal(p: Dictionary) -> bool:
	if not p.alive:
		return false
	if _step() in ["target", "second", "goal"] and p.effects.any(func(e): return defs[e.id].has("field")):
		return false
	match _step():
		"guard":
			return _damage_to(p.pid) > 0
		"target", "goal", "culprit":
			return p.pid != my_pid or not plan.get("not_me", false)
		"second":
			return p.pid not in plan.targets
	return false


## Seats clockwise from your left hand, for each number of opponents.
func _seat_spots(count: int) -> Array:
	var low := 142
	var high := 76
	var mid := 98
	return [
		[],
		[Vector2(258, 2)],
		[Vector2(158, 2), Vector2(358, 2)],
		[Vector2(2, mid), Vector2(258, 2), Vector2(514, mid)],
		[Vector2(2, mid), Vector2(190, 2), Vector2(326, 2), Vector2(514, mid)],
		[Vector2(2, mid), Vector2(130, 2), Vector2(258, 2), Vector2(386, 2), Vector2(514, mid)],
		[Vector2(2, low), Vector2(2, high), Vector2(190, 2), Vector2(326, 2), Vector2(514, high), Vector2(514, low)],
		[Vector2(2, low), Vector2(2, high), Vector2(130, 2), Vector2(258, 2), Vector2(386, 2), Vector2(514, high), Vector2(514, low)],
	][count]


func _show_table() -> void:
	_new_screen("table")
	if _card_in_hand(selected).is_empty():
		selected = 0
	rule_box.visible = _step() == "rule"
	# Clockwise from you, so neighbours on screen are neighbours in the rules.
	var mine: int = state.players.map(func(p): return p.pid).find(my_pid)
	var others: Array = state.players.slice(mine + 1) + state.players.slice(0, mine)
	var me := _me()
	_middle()
	var seat_spots := _seat_spots(others.size())
	for i: int in others.size():
		_other_seat(others[i], seat_spots[i])
	_my_seat(me)
	_log_box()

	var drink := _button("", Rect2(514, 278, 122, 78), func(): net.send({"t": "drink"}))
	drink.add_theme_stylebox_override("normal", _skin("btn_mana"))
	drink.add_theme_stylebox_override("hover", _skin("btn_mana_hover"))
	drink.disabled = not me.alive or state.supply <= 0 or state.phase != "playing"
	potion = _sprite("potion", Vector2(6, 14), drink)
	potion.pivot_offset = Vector2(24, 46)
	if drink.disabled:
		potion.modulate = Color(0.4, 0.4, 0.45)
	if _should_drink(me):
		pulses.append(_rim(drink, INK, -1, 2))
	var awake := not drink.disabled
	_label("DRINK", Rect2(54, 25, 64, 12), GOLD if awake else GREY, true, drink)
	_label("[Space]", Rect2(54, 41, 64, 12), INK if awake else GREY, true, drink)
	var icon := _button("", Rect2(612, 2, 24, 24), _toggle_sound)
	icon.tooltip_text = "Sound"
	_sprite("sound_off" if fx.muted else "sound_on", Vector2(6, 7), icon)
	icon = _button("", Rect2(612, 28, 24, 24), func():
		_toggle_flashes()
		_show_table())
	icon.tooltip_text = "Spell flashes: " + ("off" if spells.calm else "on")
	_sprite("flash_off" if spells.calm else "flash_on", Vector2(6, 7), icon)

	_hand(me)
	_show_arrows()
	_action_bar(me)
	if state.phase == "over":
		win_panel = _panel(Rect2(150, 96, 340, 124), "panel_turn")
		win_panel.visible = false
		var l := _fit(_label("%s wins!" % state.winner, Rect2(8, 12, 162, 34), GOLD, true, win_panel), 7)
		l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		l.scale = Vector2(2, 2)
		_button("Back to lobby", Rect2(100, 84, 140, 26), func(): net.send({"t": "lobby"}), win_panel, true)


## Draw pile, mana crystals, the event, rules and the spell being cast.
func _middle() -> void:
	for i in clampi(ceili(state.deck / 36.0), 0, 4):
		_sprite("cardback", DECK_POS - Vector2(i, i) * 1.5, screen)
	if state.peek != "":
		_chip(state.peek, DECK_POS + Vector2(7, 13), screen, Callable(), true, "On top of the draw pile:\n")
	_label("x%d" % state.deck, Rect2(DECK_POS + Vector2(-4, 43), Vector2(38, 12)), INK, true)

	var heap := Crystals.new()
	heap.pool = pool
	heap.position = POOL_POS
	screen.add_child(heap)
	_plate("%d mana" % state.supply, POOL_POS + Vector2(0, 2), Color("8fdcff"))

	if state.event:
		var d: Dictionary = defs[state.event.id]
		var spot := _button("", Rect2(EVENT_POS, Vector2(76, 82)), _on_thing_clicked.bind(state.event.uid, 0))
		for style in ["normal", "hover", "pressed"]:
			spot.add_theme_stylebox_override(style, _skin("panel_target" if _step() == "aim" else "panel"))
		spot.tooltip_text = _tip(d)
		_label(d.name, Rect2(4, 3, 68, 22), Color("7ff0e4"), true, spot)
		event_spot = spot
		spot.visible = clock >= event_at
		_label(d.text, Rect2(4, 25, 68, 55), INK, true, spot)

	var y := 161
	for rule in state.rules:
		var row := _bare_button(Rect2(196, y, 248, 13), _on_rule_clicked.bind(rule.uid))
		var strip := ColorRect.new()
		strip.color = Color(0.17, 0.09, 0.28, 0.9)
		strip.size = Vector2(248, 12)
		strip.mouse_filter = MOUSE_FILTER_IGNORE
		row.add_child(strip)
		row.tooltip_text = _wrap("Rule: " + rule.text) + "\nClick when someone breaks it."
		_label("RULE", Rect2(4, 0, 28, 12), GOLD if _step() != "aim" else RED, false, row)
		var words := _label(rule.text, Rect2(33, 0, 212, 12), Color("e0b0ff"), false, row)
		words.autowrap_mode = TextServer.AUTOWRAP_OFF
		words.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		y += 13 if state.rules.size() < 3 else 11

	if state.pending and state.pending.card != "":
		cast_card = _card_visual(state.pending.card, screen)
		cast_card.position = CAST_POS
		cast_card.visible = clock >= cast_at


## Text on a small dark plate, centred on x. Shrinks rather than run into the seats.
func _plate(text: String, at: Vector2, colour: Color, pulse := false) -> Label:
	var wide := minf(theme.default_font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, TEXT_SIZE).x + 14, 480)
	var back := ColorRect.new()
	back.color = Color(0.07, 0.05, 0.1, 0.8)
	back.position = Vector2(roundf(at.x - wide / 2), at.y)
	back.size = Vector2(wide, 13)
	back.mouse_filter = MOUSE_FILTER_IGNORE
	screen.add_child(back)
	var l := _fit(_label(text, Rect2(2, 0, wide - 4, 13), colour, true, back))
	if pulse:
		pulses.append(l)
	return l


## What a card is coloured by: attacks by their element, the rest by their type.
func _kind(d: Dictionary) -> String:
	return d.element if d.type == "offensive" else d.type


func _card_colour(id: String) -> Color:
	return KINDS.get(_kind(defs[id]), Color("603820"))


## The latest news in the corner. Click it for more.
func _log_box() -> void:
	var rect := Rect2(2, 2, 330, 150) if log_open else Rect2(2, 2, 124, 54)
	if log_open:
		log_button = _button("", rect, _toggle_log)
		for style in ["normal", "hover", "pressed"]:
			log_button.add_theme_stylebox_override(style, _skin("panel"))
		log_button.z_index = 3
	else:
		log_button = _bare_button(rect, _toggle_log)
		var back := ColorRect.new()
		back.color = Color(0.07, 0.05, 0.1, 0.72)
		back.size = rect.size
		back.mouse_filter = MOUSE_FILTER_IGNORE
		log_button.add_child(back)
	log_button.tooltip_text = "Click to close" if log_open else "Click to see more"
	# The newest lines that fit. The smaller letters of the small box make room for long names.
	var box := Rect2(Vector2(5, 3), rect.size - Vector2(8, 6))
	var size := TEXT_SIZE if log_open else 11
	var text := ""
	for i in range(state.log.size() - 1, -1, -1):
		var more: String = state.log[i] + ("\n" + text if text else "")
		if text and _text_size(more, box.size.x, size).y > box.size.y:
			break
		text = more
	var l := _label(text, box, Color("cfc8de"), false, log_button)
	l.add_theme_font_size_override("font_size", size)
	l.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM


func _toggle_log() -> void:
	log_open = not log_open
	_show_table()


func _show_arrows() -> void:
	var arrows := Arrows.new()
	arrows.main = self
	arrows.set_anchors_preset(PRESET_FULL_RECT)
	arrows.mouse_filter = MOUSE_FILTER_IGNORE
	screen.add_child(arrows)
	if state.pending and steps.is_empty():
		var hit: Array = state.pending.damage.map(func(h): return h.pid)
		for pid in state.pending.targets:
			if pid not in hit:
				hit.append(pid)
		var from := CAST_POS + Vector2(42, 42)
		if state.pending.card == "":      # a redirected spell has no card of its own
			from = _centre(state.pending.caster)
		for pid in hit:
			arrows.links.append({"from": from, "to": _edge_towards(pid, from),
				"colour": Color("ff6a55") if _damage_to(pid) else Color("d890ff")})
	if _step() in ["target", "second", "goal", "guard", "aim", "culprit"]:
		arrows.aim_from = _centre(my_pid)
		if plan.has("card") and card_at.has(plan.card):
			arrows.aim_card = plan.card


## Where a line to this wizard meets their name plate.
func _edge_towards(pid: int, from: Vector2) -> Vector2:
	if not panels.has(pid):
		return from
	var node: Control = panels[pid].node
	return from.clamp(node.position, node.position + node.size)


func _bare_button(rect: Rect2, action: Callable, parent: Node = null) -> Button:
	var b := _button("", rect, action, parent)
	for style in ["normal", "hover", "pressed"]:
		b.add_theme_stylebox_override(style, StyleBoxEmpty.new())
	b.custom_minimum_size = Vector2.ZERO
	b.add_theme_font_size_override("font_size", 1)   # or the empty text sets a minimum height
	b.size = rect.size
	return b


## A card lying on the table, as a small icon with the full card in its tooltip.
func _chip(id: String, pos: Vector2, parent: Node, action: Callable, lit := false, intro := "") -> Button:
	var b := _bare_button(Rect2(pos, Vector2(17, 17)), action if action.is_valid() else func(): pass, parent)
	b.tooltip_text = intro + _tip(defs[id])
	var edge := ColorRect.new()
	edge.color = GOLD if lit else Color("8a7ea6")
	edge.size = Vector2(17, 17)
	edge.mouse_filter = MOUSE_FILTER_IGNORE
	b.add_child(edge)
	var back := ColorRect.new()
	back.color = _card_colour(id)
	back.position = Vector2.ONE
	back.size = Vector2(15, 15)
	back.mouse_filter = MOUSE_FILTER_IGNORE
	b.add_child(back)
	var pic := _sprite(id, Vector2(1.5, 1.5), b)
	pic.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	pic.size = Vector2(14, 14)
	pic.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	return b


func _wrap(text: String, width := 46) -> String:
	var out := ""
	var used := 0
	for word in text.split(" "):
		if used > 0 and used + word.length() > width:
			out += "\n"
			used = 0
		elif used > 0:
			out += " "
		out += word
		used += word.length() + 1
	return out


func _tip(d: Dictionary) -> String:
	var lines := "%s (%s)\n%s" % [d.name, d.type, _wrap(d.full)]
	if d.has("cost"):
		lines += "\nCosts %d mana" % _cost(d)
		for need in d.get("discard", []):
			lines += ", 1 %s card" % need
	return lines


## A name plate that can be clicked as a target. The caller fills in the rest.
func _plaque(p: Dictionary, rect: Rect2) -> Button:
	var b := _button("", rect, _on_player_clicked.bind(p.pid))
	var skin := "panel" if p.alive else "panel_dead"
	if _is_goal(p):
		skin = "panel_target"
		b.mouse_default_cursor_shape = CURSOR_POINTING_HAND
	elif state.turn == p.pid:
		skin = "panel_turn"
	for style in ["normal", "hover", "pressed"]:
		b.add_theme_stylebox_override(style, _skin(skin))
	_rim(b, _seat_colour(p), 2, 1)
	# Whose turn it is, and who can be picked or is being hit, glows around the outside.
	if steps.is_empty() and state.pending and (p.pid in state.pending.targets or _damage_to(p.pid)):
		pulses.append(_rim(b, Color("ff6a55"), -2, 2))
	elif skin in ["panel_turn", "panel_target"]:
		pulses.append(_rim(b, GOLD if skin == "panel_turn" else Color("ff6a55"), -2, 2))
	return b


## A coloured line around a panel: `inset` units inside its edge, or outside if negative.
func _rim(parent: Control, colour: Color, inset: float, wide: int) -> Panel:
	var line := StyleBoxFlat.new()
	line.draw_center = false
	line.border_color = colour
	line.set_border_width_all(wide)
	line.anti_aliasing = false
	var rim := Panel.new()
	rim.add_theme_stylebox_override("panel", line)
	rim.position = Vector2.ONE * inset
	rim.size = parent.size - Vector2.ONE * inset * 2
	rim.mouse_filter = MOUSE_FILTER_IGNORE
	parent.add_child(rim)
	return rim


## The name on a plaque. Team and state stay readable, so only the name itself is ever cut.
func _name_tag(p: Dictionary, rect: Rect2, plaque: Button) -> void:
	var tail: String = " T%d" % p.team if p.team else ""
	if not _stands(p):
		tail += " (out)"
	elif not p.connected:
		tail += " (gone)"
	var l := _fit(_label(p.name + tail, rect, _seat_colour(p), false, plaque))
	var size := l.get_theme_font_size("font_size")
	var fits := func(text: String) -> bool:
		return theme.default_font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x <= rect.size.x
	var short: String = p.name
	while not fits.call(l.text) and short != "":
		short = short.left(-1)
		l.text = short.strip_edges() + "..." + tail
		plaque.tooltip_text = p.name


func _seat_colour(p: Dictionary) -> Color:
	return _colour(p) if _stands(p) else GREY


func _hearts(p: Dictionary, pos: Vector2, parent: Node) -> void:
	var hearts := Hearts.new()
	hearts.shown = seats[p.pid]
	hearts.position = pos
	hearts.mouse_filter = MOUSE_FILTER_IGNORE
	parent.add_child(hearts)


func _status(p: Dictionary, rect: Rect2, parent: Node) -> void:
	if p.debt:
		pulses.append(_label("OWES %d" % p.debt, rect, RED, false, parent))
	elif _damage_to(p.pid) > 0:
		pulses.append(_label("-%d?" % _damage_to(p.pid), rect, RED, false, parent))
	elif _preview(p) != "":
		pulses.append(_label(_preview(p), rect, RED if _preview(p).begins_with("-") else LEAF, false, parent))
	elif p.pid in state.busy or state.pending and p.pid in state.pending.waiting:
		pulses.append(_label("deciding...", rect, GOLD, false, parent))


## What the card you are about to play would do to this wizard.
func _preview(p: Dictionary) -> String:
	var uid: int = plan.get("card", selected)
	if not _my_move() or _card_in_hand(uid).is_empty() or _card_in_hand(uid).why != "":
		return ""
	var d: Dictionary = defs[_card_in_hand(uid).id]
	if p.pid in plan.get("targets", []):
		return "chosen"
	var shielded: bool = p.effects.any(func(e): return defs[e.id].has("field"))
	var hit: bool = not shielded and p.alive and (d.get("target", "") == "all"
		or d.get("target", "") == "others" and p.pid != my_pid)
	if not hit and not (_step() in ["target", "second"] and _is_goal(p)):
		return ""
	if d.has("heal"):
		var room: int = mini(d.heal, 10 - p.health)
		return "+%d health" % room if room > 0 else "full health"
	if not d.has("damage"):
		return ""
	var element: String = d.get("element", "")
	var amount: int = d.damage
	if state.event and defs[state.event.id].get("storm", "") == element:
		amount += 1
	if _me().artefacts.any(func(a): return defs[a.id].get("boost", "") == element):
		amount += 1
	if p.artefacts.any(func(a): return defs[a.id].get("resist", "") == element):
		amount -= 1
	return "-%d health" % maxi(0, amount)


## Another wizard at the table, with their hidden hand and their things in front of them.
func _other_seat(p: Dictionary, at: Vector2) -> void:
	var b := _plaque(p, Rect2(at, Vector2(124, 48)))
	var w := _wizard(p, Vector2(3, 11), b, b)
	if not _stands(p):
		w.modulate = Color(0.4, 0.4, 0.5, 0.6)
	_name_tag(p, Rect2(5, 2, 114, 13), b)
	_hearts(p, Vector2(38, 15), b)
	_sprite("drop", Vector2(38, 26), b)
	_label(str(p.mana), Rect2(48, 24, 24, 11), Color("8fdcff"), false, b)
	_sprite("cards", Vector2(76, 26), b)
	_label("%d/%d" % [p.cards, p.limit], Rect2(86, 24, 36, 11), INK, false, b)
	_status(p, Rect2(38, 35, 82, 11), b)

	var fan := Fan.new()
	fan.seat = seats[p.pid]
	fan.mouse_filter = MOUSE_FILTER_IGNORE
	screen.add_child(fan)
	if at.y < 10:              # top of the table: hand and things side by side
		fan.position = at + Vector2(4, 50)
		_things(p, at + Vector2(56, 52), 68)
	elif at.x < 320:           # left side: things below the hand
		fan.position = at + Vector2(127, 2)
		_things(p, at + Vector2(127, 27), 54)
	else:
		fan.position = at + Vector2(-51, 2)
		_things(p, at + Vector2(-57, 27), 54)
	spots[p.pid] = {"hand": fan.position + Vector2(20, 10), "things": fan.position + Vector2(30, 32)}


func _my_seat(p: Dictionary) -> void:
	var b := _plaque(p, Rect2(2, 252, 124, 104))
	_name_tag(p, Rect2(5, 3, 114, 13), b)
	_hearts(p, Vector2(6, 17), b)
	var w := _wizard(p, Vector2(2, 34), b, b)
	w.scale = Vector2(2, 2)
	if not _stands(p):
		w.modulate = Color(0.4, 0.4, 0.5, 0.6)
	_sprite("drop", Vector2(72, 38), b)
	_label(str(p.mana), Rect2(83, 36, 38, 12), Color("8fdcff"), false, b)
	_sprite("cards", Vector2(72, 53), b)
	_label("%d/%d" % [p.cards, p.limit], Rect2(83, 51, 38, 12), INK, false, b)
	_status(p, Rect2(70, 68, 52, 24), b)
	_things(p, Vector2(4, 232), 120)
	spots[p.pid] = {"hand": Vector2(320, 300), "things": Vector2(40, 240)}


## Artefacts and lasting spells in front of a wizard. They overlap when there are many.
func _things(p: Dictionary, at: Vector2, room: float) -> void:
	var things: Array = p.artefacts + p.effects
	var gap := minf(18.0, (room - 17) / maxf(1.0, things.size() - 1))
	for i: int in things.size():
		var c: Dictionary = things[i]
		var chip := _chip(c.id, at + Vector2(floorf(i * gap), 0), screen,
			_on_thing_clicked.bind(c.uid, p.pid), _thing_lit(c, p.pid))
		if c.get("used", false):
			chip.modulate = Color(0.55, 0.55, 0.6)


## Is clicking this card on the table worth something right now?
func _thing_lit(c: Dictionary, owner_pid: int) -> bool:
	match _step():
		"aim":
			return true
		"burn":
			return owner_pid == my_pid and defs[c.id].has("wild") and c.uid not in plan.fodder
		"":
			return owner_pid == my_pid and _my_move() and not c.get("used", true) \
				and (defs[c.id].has("glove") or defs[c.id].has("peek"))
	return false


## My turn, and nobody has anything left to decide.
func _my_move() -> bool:
	return state.phase == "playing" and state.turn == my_pid and not state.pending and state.busy.is_empty()


## Everything you can do right now: one prompt that names the next step, and its buttons.
func _action_bar(me: Dictionary) -> void:
	if state.phase != "playing" or not me.alive:
		return
	_button("Tap out", Rect2(540, 2, 70, 24), _ask_tap_out)
	var pend: Variant = state.pending
	if steps:
		_prompt(_step_hint(), _step_detail(), true)
		var row := []
		if _step() == "second":
			row.append(["Just one", _step_done])
		elif _step() == "aim" and pend:
			row.append(["The spell!", _on_thing_clicked.bind("spell", 0), true])
		_buttons(row + [["Cancel", _cancel]])
		_main_button("End turn" if _my_move() else ("Take it" if _damage_to(my_pid) else "Pass"))
	elif me.debt:
		_main_button("Choose")
		_prompt("You owe %d mana" % me.debt, "Drink it off, or pay with your health.", true)
		_buttons([["Lose %d health" % me.debt, func(): net.send({"t": "take_damage"})]])
	elif state.bill:
		_bill_bar(state.bill)
	elif _may_react():
		_react_bar(pend)
	elif _holding_up() != "":
		_main_button("Waiting")
		_prompt("%s lost connection" % _holding_up(), "Wait for them, or click their panel.", true)
	elif pend:
		_main_button("Waiting")
		_prompt(_pending_text(pend), _waiting_text(pend), false, pend.waiting.is_empty())
	elif state.busy:
		_main_button("Waiting")
		_prompt("Waiting for %s to decide" % _names(state.busy))
	elif state.turn != my_pid:
		_main_button("Waiting")
		if selected and _anytime(defs[_card_in_hand(selected).id]):
			_choice_bar(me)
		else:
			_prompt("%s's turn" % _name_of(state.turn), "You can already drink for your own.")
	else:
		var ready: bool = state.hand.any(func(c): return _usable(c, me))
		_main_button("End turn", func():
			_reset_choice()
			net.send({"t": "end"}), not ready and not selected)
		if selected:
			_choice_bar(me)
		elif ready:
			_prompt("Your turn: play a card", "End your turn when you are done.", true)
		elif _should_drink(me):
			_prompt("Your turn: drink to play cards", "Or end your turn.", true)
		else:
			_prompt("Nothing to play: end your turn", "Or click a card to discard or exchange it.", true)


## The one button that moves the game on. It always sits in the same place, only its text changes.
func _main_button(text: String, action := Callable(), lit := false) -> void:
	if text != main_text:
		main_text = text
		main_since = clock
	var b := _button(text, Rect2(514, 228, 122, 47), func():
		if clock - main_since > 0.4:      # you may have been aiming for what it said a moment ago
			action.call(), null, true)
	b.add_theme_font_size_override("font_size", 22)
	b.disabled = not action.is_valid()
	if lit:
		pulses.append(_rim(b, INK, -1, 2))


## What to do with the card you picked.
func _choice_bar(me: Dictionary) -> void:
	var card := _card_in_hand(selected)
	var d: Dictionary = defs[card.id]
	var short := _short_of(card, me)
	if card.why != "":
		_prompt("You can't play %s now" % d.name, card.why)
	elif short:
		_prompt("%s needs %d more mana" % [d.name, short], "Drink with the potion or Space.", true)
	else:
		_prompt("Play %s?" % d.name, d.text.replace("\n", " "), true)
	var row := [["Play", _on_play, true, card.why != "" or short > 0]]
	if _my_move():
		row += [["Discard", func(): net.send({"t": "discard", "card": selected})],
			[("Exchange (%d)" if prompt_at == "centre" else "Swap (%d)") % state.exchange_cost, func(): net.send({"t": "exchange", "card": selected}), false,
				me.mana < state.exchange_cost]]
	_buttons(row + [["Cancel", _cancel]])


## A spell is on the table and you hold something that could answer it.
func _react_bar(pend: Dictionary) -> void:
	var hurt := _damage_to(my_pid)
	var ready: bool = state.hand.any(func(c): return _usable(c, _me()))
	var timed: bool = my_pid in pend.watching
	var answer := "take it" if hurt else "pass"
	_prompt(_pending_text(pend), ("React with a card, or %s." if ready else "Drink to react, or %s.") % answer, true, timed)
	_main_button("Take it" if hurt else "Pass", func(): net.send({"t": "pass"}), not ready)


## How much mana is missing for a card that could be played otherwise.
func _short_of(card: Dictionary, me: Dictionary) -> int:
	var d: Dictionary = defs[card.id]
	return 0 if card.why != "" or _can_chain(d) else maxi(0, _cost(d) - me.mana)


## Is mana the only thing that stands between you and your next card?
func _should_drink(me: Dictionary) -> bool:
	if state.phase != "playing" or not me.alive or steps or state.bill or state.supply <= 0:
		return false
	if me.debt:
		return true
	if not (_my_move() or _may_react()):
		return false
	if selected:
		return _short_of(_card_in_hand(selected), me) > 0
	return state.hand.any(func(c): return _short_of(c, me) > 0) and not state.hand.any(func(c): return _usable(c, me))


func _prompt_room() -> float:
	if prompt_at != "centre":
		return 238.0
	# With six or more opponents the lowest seats reach down here.
	return 262.0 if state.players.size() > 6 else 400.0


## The one place that says what is going on and what to do next.
func _prompt(title: String, detail := "", loud := false, timed := false) -> void:
	var slim := prompt_at == "centre"
	if slim and not _may_react():
		detail = ""
	var font := theme.default_font
	var clock_room := 26 if timed else 0
	var wide := maxf(font.get_string_size(title, HORIZONTAL_ALIGNMENT_LEFT, -1, BIG).x,
		font.get_string_size(detail, HORIZONTAL_ALIGNMENT_LEFT, -1, TEXT_SIZE).x)
	wide = ceilf(clampf(wide + 16 + clock_room, 122, _prompt_room()) / 2) * 2
	var tall := 19 + (13 if detail else 0) + (5 if timed else 0)
	var at := Vector2(320 - wide / 2, 208 - tall)
	if prompt_at == "right":      # on top of the button that moves the game on
		at = Vector2(636 - wide, 225 - tall)
	elif prompt_at == "left":     # on top of your own wizard and their things
		at = Vector2(2, 229 - tall)
	var box := _panel(Rect2(at, Vector2(wide, tall)))
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.07, 0.05, 0.1, 0.75 if slim else 0.92)
	style.border_color = GOLD if loud else Color("5c546e")
	style.set_border_width_all(0 if slim else 1)
	box.add_theme_stylebox_override("panel", style)
	box.mouse_filter = MOUSE_FILTER_IGNORE
	_fit(_label(title, Rect2(4, 0, wide - 8 - clock_room, 18), GOLD if loud else INK, true, box), SMALLEST, BIG)
	if detail:
		_fit(_label(detail, Rect2(4, 17, wide - 8 - clock_room, 13), INK, true, box))
	if timed:
		var track := _box(Rect2(2, tall - 6, wide - 4, 4), Color("2a2438"), box)
		timer_bar = _box(Rect2(Vector2.ZERO, track.size), GOLD, track)
		timer_bar.set_meta("wide", track.size.x)
		timer_text = _label("", Rect2(wide - 28, 1, 25, 18), GOLD, true, box)
		timer_text.add_theme_font_size_override("font_size", BIG)
		_tick()


## A centred row of [text, action, gold, disabled] above your hand.
func _buttons(row: Array) -> void:
	# Four share the space that the prompt leaves between your wizard and the main button.
	var wide := 98 if row.size() < 4 else (94 if prompt_at == "centre" else 64)
	var all := row.size() * (wide + 2)
	var x := 320 - all / 2
	if prompt_at == "right":
		x = mini(x, 396 - all)
	elif prompt_at == "left":
		x = maxi(x, 244)
	for o in row:
		var b := _button(o[0], Rect2(x + 1, 210, wide, 24), o[1], null, o.size() > 2 and o[2])
		b.disabled = o.size() > 3 and o[3]
		x += wide + 2


## Somebody who dropped out while the game can't go on without them.
func _holding_up() -> String:
	var needed: Array = state.pending.waiting if state.pending else (state.busy if state.busy else [state.turn])
	for p in state.players:
		if p.pid in needed and p.alive and not p.connected:
			return p.name
	return ""


func _name_of(pid: int) -> String:
	return _player(pid).get("name", "someone")


## Who is casting what at whom. Long names can push the caster out: the arrows still show them.
func _pending_text(pend: Dictionary) -> String:
	var whom: Array = pend.targets.duplicate()
	for hit in pend.damage:
		if hit.pid not in whom:
			whom.append(hit.pid)
	var text: String = pend.name
	if whom:
		text += " at " + _names(whom)
	if _damage_to(my_pid):
		text += ": -%d health" % _damage_to(my_pid) if whom.size() == 1 else ", you lose %d" % _damage_to(my_pid)
	var full := ("You cast " if pend.caster == my_pid else _name_of(pend.caster) + " casts ") + text
	if pend.card == "":      # a redirected spell
		full = text
	var room := _prompt_room() - 34
	return full if theme.default_font.get_string_size(full, HORIZONTAL_ALIGNMENT_LEFT, -1, TEXT_SIZE).x <= room else text


func _waiting_text(pend: Dictionary) -> String:
	return "Waiting for %s to react" % _names(pend.waiting if pend.waiting else pend.watching)


## "you", "Ann and you" or "4 wizards".
func _names(pids: Array) -> String:
	if pids.size() > 2:
		return "%d wizards%s" % [pids.size(), ", you too" if my_pid in pids else ""]
	return " and ".join(pids.map(func(pid): return "you" if pid == my_pid else _name_of(pid)))


func _step_hint() -> String:
	match _step():
		"burn":
			var need: String = steps[0].get_slice(":", 1)
			return "Discard %s %s card to pay" % ["an" if need in ["ice", "electric"] else "a", need]
		"guard":
			return "Click the wizard to protect"
		"goal":
			return "Click who gets it instead"
		"second":
			return "Click a second wizard"
		"aim":
			return "Click any card on the table"
		"swap":
			return "Pick the card to swap"
		"culprit":
			return "Who broke the rule?"
		"rule":
			return "Write your rule."
	return "Choose a target: click a wizard"


## Which card this is for, how far along you are and what it will do.
func _step_detail() -> String:
	if not plan.has("card"):
		return ""
	var d: Dictionary = defs[_card_in_hand(plan.card).id]
	if _step() == "aim":
		return ""      # rules on the table must stay clickable
	var text: String = d.name
	if plan.get("total", 1) > 1:
		text += ", step %d of %d" % [plan.total - steps.size() + 1, plan.total]
	if _step() == "target":
		text += ". " + ("Not yourself." if plan.not_me else "You can pick yourself too.")
	return text


func _bill_bar(bill: Dictionary) -> void:
	var options := []
	if bill.k not in ["health", "mana"]:
		_main_button("Choose")
	match bill.k:
		"health":
			_prompt("You are about to lose %d health" % bill.amount, "", true)
			_main_button("Take it", func(): net.send({"t": "answer", "how": "take"}))
			if bill.focus:
				options.append(["Lose mana", "mana"])
		"mana":
			_prompt("You are about to lose %d mana" % bill.amount, "", true)
			_main_button("Take it", func(): net.send({"t": "answer", "how": "take"}))
		"visit":
			_prompt("The Archmage is here: drink now!", "Or lose mana.", true)
			options = [["Lose %d mana" % bill.amount, "take"]]
		"transmute":
			_prompt("Trade %d health for 1 mana?" % bill.amount, "", true)
			options = [["Trade", "trade"], ["No thanks", "take"]]
		"discard":
			_prompt("Pick %d card%s to discard" % [bill.amount, "s" if bill.amount > 1 else ""], "Click %s in your hand." % ("them" if bill.amount > 1 else "it"), true)
		"steal":
			_prompt("Pick a card to steal", "This is their hand.", true)
	if bill.cap:
		options.append(["Magic Cap", "cap"])
	_buttons(options.map(func(o): return [o[0], func(): net.send({"t": "answer", "how": o[1]}), o[1] == "cap"]))


func _toggle_flashes() -> void:
	spells.calm = not spells.calm
	_save("last", {"calm": spells.calm})


func _toggle_sound() -> void:
	fx.muted = not fx.muted
	_save("last", {"muted": fx.muted})
	_show_table()


func _card_visual(id: String, parent: Node, affordable := true) -> Control:
	var d: Dictionary = defs[id]
	var c := Control.new()
	c.size = Vector2(84, 122)
	c.mouse_filter = MOUSE_FILTER_IGNORE
	parent.add_child(c)
	_sprite("frame_" + _kind(d), Vector2.ZERO, c)
	var title := _label(d.name, Rect2(4, 3, 76, 23), INK, true, c)
	title.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_sprite(id, Vector2(28, 27), c)
	_label(d.text, Rect2(7, 58, 72, 47), DARK, false, c)
	var kind: String = {"offensive": d.get("element", "") + " spell", "supporting": "support",
		"defensive": "defence"}.get(d.type, d.type)
	_label(kind.capitalize(), Rect2(4, 105, 76, 12), INK, true, c)
	if d.has("cost"):      # beside the picture, so it shows while the card is tucked away
		_box(Rect2(5, 27, 22, 14), Color(0.07, 0.05, 0.1, 0.8), c)
		_label(str(_cost(d)), Rect2(8, 28, 10, 12), INK if affordable else RED, false, c)
		_sprite("drop", Vector2(16, 30), c)
		# The cards it eats, each as a tiny card in its own colour. On the left, where the next card
		# in your hand does not cover them.
		var needs: Array = d.get("discard", [])
		for i in needs.size():
			var at: Vector2 = Vector2(5 + i * 13, 42)
			_box(Rect2(at, Vector2(12, 14)), GOLD, c)
			_box(Rect2(at + Vector2.ONE, Vector2(10, 12)), KINDS[needs[i]].darkened(0.35), c)
			_sprite("el_" + needs[i], at + Vector2(2, 3), c)
	return c


func _box(rect: Rect2, colour: Color, parent: Node) -> ColorRect:
	var b := ColorRect.new()
	b.color = colour
	b.position = rect.position
	b.size = rect.size
	b.mouse_filter = MOUSE_FILTER_IGNORE
	parent.add_child(b)
	return b


func _usable(card: Dictionary, me: Dictionary) -> bool:
	var d: Dictionary = defs[card.id]
	if state.offer:
		return true
	match _step():
		"burn":
			var need: String = steps[0].get_slice(":", 1)
			return card.uid == plan.card or card.uid in plan.fodder or need in [d.get("element", ""), d.type]
		"swap":
			return true
		"":
			pass
		_:
			return card.uid == plan.get("card", 0)
	if state.bill:
		return state.bill.k == "discard"
	return card.why == "" and (me.mana >= _cost(d) or _can_chain(d))


func _hand(me: Dictionary) -> void:
	var shown_cards: Array = state.offer if state.offer else state.hand
	var count: int = shown_cards.size()
	var step := mini(76, (376 - 84) / maxi(1, count - 1))
	var left := 320 - (step * (count - 1) + 84) / 2
	var delay := deal_wait
	var known := {}
	var fresh := []
	# Only when you have something to choose do cards glow, sit higher, or say what they lack.
	var choosing: bool = me.alive and state.phase == "playing" and (_my_move() or _may_react() or steps or state.bill)
	for i in count:
		var card: Dictionary = shown_cards[i]
		var d: Dictionary = defs[card.id]
		# Tucked under the edge of the screen in a slight arc, until you point at one.
		var bow := absf(i - (count - 1) / 2.0)
		var base := Vector2(left + i * step, 236 if state.offer else 288 + roundi(bow * bow * 0.8))
		var taken: bool = card.uid == plan.get("card", 0) or card.uid in plan.get("fodder", [])
		var lit: bool = choosing and not taken and _usable(card, me)
		if lit and not state.offer:
			base.y -= 10
		var b := _bare_button(Rect2(base, Vector2(84, 122)), _on_card_pressed.bind(card.uid))
		b.tooltip_text = _tip(d)
		var pic := _card_visual(card.id, b, me.mana >= _cost(d))
		if not _usable(card, me):
			pic.modulate = Color(0.5, 0.46, 0.55) if choosing else Color(0.72, 0.68, 0.76)
		if lit:
			pulses.append(_rim(b, GOLD, -1, 2))
		elif choosing and steps.is_empty() and not state.bill and _short_of(card, me):
			pic.modulate = Color(0.8, 0.78, 0.86)
			var seen := minf(76, step - 5) if i < count - 1 else 76.0      # the next card covers the rest
			var note := _box(Rect2(4, 57, 76, 13), Color(0.05, 0.16, 0.3, 0.95), b)
			note.name = "note"
			_fit(_label(("Drink %d more" if seen > 48 else "Drink %d") % _short_of(card, me),
				Rect2(1, 0, seen - 2, 13), Color("8fdcff"), true, note))
		if not card_at.has(card.uid):
			delay += 0.12
			card_at[card.uid] = {"pos": DECK_POS - Vector2(20, 30), "delay": delay}
			if not state.offer and not state.pending:
				fresh.append(card_at[card.uid])
		elif state.pending:      # no time to admire cards while a spell is coming
			card_at[card.uid].erase("t")
		known[card.uid] = card_at[card.uid]
		b.position = card_at[card.uid].pos.round()
		b.visible = card_at[card.uid].delay <= 0.0
		cards.append({"node": b, "uid": card.uid, "base": base})
	card_at = known
	# What you draw is laid on the table side by side, turned over, and then taken up together.
	for i in fresh.size():
		var gap := minf(90, 400.0 / fresh.size())
		fresh[i].merge({"t": 0.0, "from": deal_from - Vector2(42, 61), "leave": 1.25 + (fresh.size() - 1 - i) * 0.12,
			"slot": Vector2(278 + (i - (fresh.size() - 1) / 2.0) * gap, 72)})


## Cards overlap, so trust what is visibly raised over what lies on top.
func _on_card_pressed(uid: int) -> void:
	_on_card_clicked(hovered if hovered else uid)


# ---- things moving across the table --------------------------------------

func _fly(id: String, from: Vector2, to: Vector2, delay: float, landed := Callable()) -> void:
	var t := _sprite(id, from, fx)
	var half: Vector2 = t.texture.get_size() / 2
	t.visible = false
	t.pivot_offset = half
	var lift := minf(30, from.distance_to(to) * 0.15)
	var move := func(k: float):
		t.position = (from.lerp(to, k) - half - Vector2(0, sin(k * PI) * lift)).snappedf(0.5)
	var tw := t.create_tween()
	tw.tween_interval(delay + 0.001)
	tw.tween_callback(t.show)
	tw.tween_method(move, 0.0, 1.0, 0.4).set_ease(Tween.EASE_IN_OUT).set_trans(Tween.TRANS_QUAD)
	if landed.is_valid():
		tw.tween_callback(landed)
	tw.tween_callback(t.queue_free)


## Somebody else draws: the card is laid face down in front of them before they take it.
func _draw_for(from: Vector2, hand: Vector2, delay: float, slot: float, landed: Callable) -> void:
	var c := _sprite("cardback", from, fx)
	var half: Vector2 = c.texture.get_size() / 2
	c.pivot_offset = half
	c.visible = false
	var spot := hand.lerp(Vector2(320, 130 if hand.y < 80 else 215), 0.42) + Vector2(slot * 24, 0)
	var move := func(k: float, a: Vector2, b: Vector2, s0: float, s1: float, lift: float):
		c.position = (a.lerp(b, k) - half - Vector2(0, sin(k * PI) * lift)).snappedf(0.5)
		c.scale = Vector2.ONE * lerpf(s0, s1, k)
	var t := c.create_tween()
	t.tween_interval(delay + 0.001)
	t.tween_callback(func():
		c.show()
		fx.sound("draw"))
	t.tween_method(move.bind(from, spot, 0.8, 1.3, 26.0), 0.0, 1.0, 0.4).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_CUBIC)
	t.tween_method(move.bind(spot, spot, 1.3, 1.0, 0.0), 0.0, 1.0, 0.1)
	t.tween_callback(func(): fx.burst(spot, Fx.HEX, 10, 60, 0))
	t.tween_interval(0.4)
	t.tween_method(move.bind(spot, hand, 1.0, 0.47, 8.0), 0.0, 1.0, 0.3).set_ease(Tween.EASE_IN_OUT).set_trans(Tween.TRANS_QUAD)
	t.tween_callback(landed)
	t.tween_callback(c.queue_free)


## Compare with what was on the table before, and move cards and crystals to match.
func _move_things(events: Array) -> void:
	var robbed := {}
	var swapped := []
	var played := {}
	for e in events:
		if e.k == "note" and e.text == "STOLEN":
			robbed[e.pid] = true
		elif e.k == "note" and e.text == "SWAPPED":
			swapped.append(e.pid)
		elif e.k == "play":
			played[e.pid] = played.get(e.pid, 0) + 1
	var wait := deal_wait
	var dealt := 0
	for p in state.players:
		if p.pid != my_pid:
			dealt += maxi(0, p.cards - seats[p.pid].had)
	for p in state.players:
		var seat: Dictionary = seats[p.pid]
		var hand: Vector2 = spots[p.pid].hand
		var more: int = p.cards - seat.had
		seat.had = p.cards
		if p.pid == my_pid:
			seat.cards = p.cards
		if more > 0:
			var from := DECK_POS + Vector2(15, 21)
			for victim in robbed:
				if victim != p.pid:
					from = spots[victim].hand
			if p.pid != my_pid:
				for i in more:
					if dealt > 6:      # everyone at once: deal briskly
						_fly("cardback_small", from, hand, wait, _land_card.bind(seat, p.pid))
						wait += 0.05
					else:
						_draw_for(from, hand, wait + i * 0.13, i - (more - 1) / 2.0, _land_card.bind(seat, p.pid))
		elif more < 0:
			seat.cards = p.cards
			if not robbed.has(p.pid) and swapped.is_empty():
				for i in mini(-more - played.get(p.pid, 0), 7):
					_fly("cardback_small", hand, DISCARD_POS + Vector2(16, 21), 0.1 + i * 0.08, _vanish)
		for other in swapped:
			_fly("cardback_small", spots[other].hand, hand, 0.1)

		var richer: int = (p.mana - p.debt) - seat.worth
		seat.worth = p.mana - p.debt
		var plate := _centre(p.pid)
		for i in mini(absi(richer), 12):
			var spread := Vector2(randf_range(-22, 22), randf_range(-18, 0))
			if richer > 0:
				_fly("crystal_%d" % (i % 4), POOL_POS + spread, plate, i * 0.05)
			elif state.supply > pool.last:      # spent mana goes back on the heap
				_fly("crystal_%d" % (i % 4), plate, POOL_POS + spread, i * 0.05)
	pool.last = state.supply


func _vanish() -> void:
	fx.burst(DISCARD_POS + Vector2(16, 21), Fx.HEX, 9, 40, -30)


## The discarded cards reappear, sweep once around the mana pool and land on the draw pile.
func _shuffle_deck(amount: int) -> void:
	fx.sound("event")
	fx.float_text(Vector2(320, 60), "RESHUFFLE", GOLD)
	fx.burst(DISCARD_POS + Vector2(16, 21), Fx.HEX, 40, 90, -30)
	for i in clampi(amount, 3, 18):
		var t := _sprite("cardback_small", DISCARD_POS, fx)
		t.pivot_offset = Vector2(7, 10)
		t.visible = false
		var lap := func(k: float):
			var angle := PI + k * TAU
			var reach := Vector2(lerpf(82, 119, k), 58 * sin(k * PI) + 4)
			t.position = (Vector2(320, 109) + Vector2(cos(angle), sin(angle)) * reach - Vector2(7, 10)).snappedf(0.5)
			t.scale.x = absf(cos(k * TAU + i)) * 0.8 + 0.2      # tumbling
		var tw := t.create_tween()
		tw.tween_interval(0.001 + i * 0.03)
		tw.tween_callback(t.show)
		tw.tween_method(lap, 0.0, 1.0, 0.8).set_ease(Tween.EASE_IN_OUT).set_trans(Tween.TRANS_SINE)
		if i % 3 == 0:
			tw.tween_callback(fx.sound.bind("draw"))
		tw.tween_callback(t.queue_free)


func _land_card(seat: Dictionary, pid: int) -> void:
	fx.sound("draw")
	seat.cards = mini(seat.cards + 1, seat.had)


# ---- clicks -------------------------------------------------------------

func _unhandled_key_input(event: InputEvent) -> void:
	if event.is_pressed() and event.keycode == KEY_F11:
		var full := get_window().mode == Window.MODE_FULLSCREEN
		get_window().mode = Window.MODE_WINDOWED if full else Window.MODE_FULLSCREEN
	if shown == "table" and event.is_pressed() and not event.is_echo() \
			and not confirm.visible and not rule_box.visible and not offline.visible:
		if event.keycode == KEY_SPACE:
			net.send({"t": "drink"})
		elif event.keycode == KEY_ESCAPE and steps:
			_cancel()
		elif event.keycode == KEY_F2:
			prompt_at = {"right": "left", "left": "centre", "centre": "right"}[prompt_at]
			_show_table()


func _cancel() -> void:
	_reset_choice()
	_show_table()


func _on_card_clicked(uid: int) -> void:
	if _me().is_empty() or not _me().alive or state.phase != "playing":
		return
	if state.bill and state.bill.k in ["discard", "steal"]:
		net.send({"t": "answer", "card": uid})
		return
	var card := _card_in_hand(uid)
	if card.is_empty():
		return
	match _step():
		"burn":
			if uid != plan.card and _usable(card, _me()) and uid not in plan.fodder:
				plan.fodder.append(uid)
				_step_done()
			return
		"swap":
			plan.card = uid
			_step_done()
			return
	if _may_react():
		if my_pid in state.pending.watching and card.why == "":
			net.send({"t": "hold"})    # stops the clock while we choose
		if card.why != "":
			_refuse(uid, card.why)
		else:
			selected = uid
			_on_play()
		return
	var again := uid == selected and steps.is_empty()
	_reset_choice()
	selected = 0 if again else uid
	_show_table()
	if selected and card.why != "" and not _my_move():      # in your turn the prompt explains it
		_refuse(uid, card.why)


## Say why a card can't be played, right above it.
func _refuse(uid: int, why: String) -> void:
	for c in cards:
		if c.uid == uid:
			fx.notice(Vector2(c.base.x + 42, 240), why)


## Work out everything the player has to click for this card, then ask for it.
func _on_play() -> void:
	if _card_in_hand(selected).is_empty():
		return      # it left the hand just as Play was pressed
	var d: Dictionary = defs[_card_in_hand(selected).id]
	var chained := _can_chain(d)
	if not chained and _me().mana < _cost(d):
		_refuse(selected, "You need %d mana. Drink up!" % _cost(d))
		return
	plan = {"t": "play", "card": selected, "fodder": [], "targets": [], "anytime": _anytime(d),
		"n": state.pending.n if state.pending else 0, "not_me": chained or d.get("target", "") == "other"}
	steps.clear()
	if chained:
		steps.append("goal")
	else:
		for need in d.get("discard", []):
			steps.append("burn:" + need)
		if d.has("prevent") or d.has("redirect"):
			if state.pending.damage.size() == 1:
				plan.guard = state.pending.damage[0].pid
			else:
				steps.append("guard")
		if d.has("redirect"):
			steps.append("goal")
		if d.has("annihilate"):
			steps.append("aim")
		if d.has("rule"):
			steps.append("rule")
			rule_edit.text = ""
		if d.get("target", "") in ["any", "other", "two"]:
			steps.append("target")
		if d.get("target", "") == "two":
			steps.append("second")
	plan.total = steps.size()
	_next_step()


func _step_done() -> void:
	steps.pop_front()
	_next_step()


func _next_step() -> void:
	if steps:
		_show_table()
		if _step() == "rule":
			rule_edit.grab_focus()
		return
	if plan.t == "play":
		cast_from = card_at[plan.card].pos
	net.send(plan)
	_reset_choice()
	_show_table()


func _on_player_clicked(pid: int) -> void:
	for p in state.players:
		if p.pid != pid:
			continue
		if _is_goal(p):
			match _step():
				"guard":
					plan.guard = pid
				"culprit":
					plan.pid = pid
				_:
					plan.targets.append(pid)
			_step_done()
		elif steps.is_empty() and not p.connected and p.alive and state.phase == "playing":
			_ask("Carry on without %s?" % p.name, "They can't rejoin this match after that.", "Wait for them", "Remove them",
				func(): net.send({"t": "tap_out", "pid": pid}))
		return


## An artefact, a lasting spell, the event or (as "spell") the card being cast.
func _on_thing_clicked(uid: Variant, owner_pid: int) -> void:
	if _step() == "aim":
		plan.aim = uid
		_step_done()
		return
	if owner_pid == 0:
		return
	var thing := {}
	for p in state.players:
		for c in p.artefacts + p.effects:
			if c.uid == uid:
				thing = c
	if _thing_lit(thing, owner_pid):
		if _step() == "burn":
			plan.fodder.append(uid)
			_step_done()
		elif defs[thing.id].has("glove"):
			_reset_choice()
			plan = {"t": "use", "item": uid, "n": 0, "anytime": false}
			steps.append("swap")
			_show_table()
		else:
			net.send({"t": "use", "item": uid})
	else:
		_on_player_clicked(owner_pid)   # the icon lies on top of the wizard's panel


func _on_rule_clicked(uid: int) -> void:
	if _step() == "aim":
		_on_thing_clicked(uid, 0)
	elif steps.is_empty() and _me().get("alive", false) and state.phase == "playing":
		_reset_choice()
		plan = {"t": "report", "rule": uid, "n": state.pending.n if state.pending else 0, "anytime": true}
		steps.append("culprit")
		_show_table()
