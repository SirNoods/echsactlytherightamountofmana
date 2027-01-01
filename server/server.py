#!/usr/bin/env python3
"""The game server. One port serves the browser version and the matches (JSON over WebSocket).
Standard library only."""
import argparse
import asyncio
import hashlib
import hmac
import json
import secrets
from pathlib import Path

from rules import DATA, Game, RuleError, clean_born, clean_look
from websocket import Socket, accept_key

PROTOCOL = 3     # raise it, here and in main.gd, when old and new versions can't play together
MAX_NAME = 24    # letters in a nickname, the same number as in main.gd
PING = 3         # seconds between signs of life
QUIET = 20       # seconds without an answer before someone counts as gone
KEEP = 300       # seconds an empty lobby or match waits for somebody to come back
ROOMS = 50       # lobbies at the same time
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"      # no lookalikes
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".png": "image/png",
         ".wasm": "application/wasm"}

rooms = {}       # code -> Room
pages = {}       # path -> (content type, headers, body)
password = ""    # needed to open a lobby. Empty: anyone may


class Room:
    """One lobby and the matches played in it. Whoever has the link may join."""

    def __init__(self):
        self.code = "".join(secrets.choice(LETTERS) for _ in range(6))
        self.game = Game()
        self.clients = {}    # pid -> Socket
        self.tokens = {}     # secret token -> pid, for reconnecting
        self.timed = None    # the last spell that got a reaction timer
        self.cleanup = None  # running while nobody is connected
        rooms[self.code] = self

    def close(self):
        rooms.pop(self.code, None)

    def broadcast(self):
        self.start_timer()
        for pid, sock in self.clients.items():
            sock.send(self.game.view(pid))

    def start_timer(self):
        """Bystanders only get a few seconds to jump in on each spell."""
        pend = self.game.pending
        if not pend or pend is self.timed or not pend["watching"]:
            return
        self.timed = pend

        def time_up():
            if self.game.pending is pend:
                self.game.expire(pend["n"])
                self.broadcast()
        asyncio.get_running_loop().call_later(self.game.react + 1, time_up)

    def join(self, msg, sock):
        game = self.game
        pid = self.tokens.get(str(msg.get("token", "")))
        if pid and any(p.pid == pid for p in game.players):
            token = msg["token"]
            game.player(pid).connected = True
            if pid in self.clients:      # a dead connection we had not noticed yet, or a second window
                self.clients[pid].dismiss({"t": "replaced", "msg": "You joined from another window. "
                                           "To play twice, use two names."})
        else:
            name = str(msg.get("name", "")).strip()[:MAX_NAME] or "Wizard"
            pid = game.add_player(name)
            for old in [t for t, i in self.tokens.items() if i == pid]:
                del self.tokens[old]
            token = secrets.token_hex(16)
            self.tokens[token] = pid
        game.player(pid).look = clean_look(msg.get("look"))
        game.player(pid).born = clean_born(msg.get("born"))
        self.clients[pid] = sock
        if self.cleanup:
            self.cleanup.cancel()
            self.cleanup = None
        sock.send({"t": "welcome", "pid": pid, "token": token, "lobby": self.code,
                   "defs": DATA["cards"], "protocol": PROTOCOL})
        return pid

    def handle(self, pid, msg):
        game = self.game
        kind = msg.get("t")
        if kind == "start":
            game.set_house(pid, msg)
            game.start(**game.house)
        elif kind == "house":
            game.set_house(pid, msg)
        elif kind == "look":
            game.player(pid).look = clean_look(msg.get("look"))
        elif kind == "lobby":
            game.to_lobby()
        else:
            game.act(pid, msg)

    def leave(self, pid):
        del self.clients[pid]
        if self.game.phase == "lobby":
            self.game.remove_player(pid)
        else:
            self.game.player(pid).connected = False
        if not self.clients:
            if self.game.phase == "over":
                self.game.to_lobby()
            self.cleanup = asyncio.get_running_loop().call_later(KEEP, self.close)
        self.broadcast()


class Closed(RuleError):
    pass


def find_room(msg):
    """The lobby this player asks for, or a new one."""
    if msg.get("protocol") != PROTOCOL:
        raise RuleError("Your game and the server are different versions. Get the newest, "
                        "or reload the page.")
    code = str(msg.get("lobby", "")).lower()
    if code:
        if code not in rooms:
            raise Closed("That lobby is closed. Ask for a new link, or open your own.")
        return rooms[code]
    if password and not hmac.compare_digest(str(msg.get("password", "")).encode(), password.encode()):
        raise RuleError("Wrong password." if msg.get("password")
                        else "You need the password to open a lobby here.")
    if len(rooms) >= ROOMS:
        raise RuleError("This server has no room for another lobby.")
    return Room()


async def play(sock):
    """Everything one player says, from joining to leaving."""
    room = pid = None
    beat = asyncio.create_task(heartbeat(sock))
    try:
        while (line := await asyncio.wait_for(sock.receive(), QUIET)) is not None:
            if not line:
                continue
            try:
                msg = json.loads(line)
                if not isinstance(msg, dict):
                    raise ValueError("not an object")
                if pid is None:
                    if msg.get("t") != "join":
                        break       # nothing else counts before that
                    try:
                        room = find_room(msg)
                        pid = room.join(msg, sock)
                    except RuleError as e:
                        await asyncio.sleep(1)      # slows down guessing
                        sock.dismiss({"t": "error", "msg": str(e), "closed": isinstance(e, Closed)})
                        await asyncio.sleep(1)
                        break
                elif room.clients.get(pid) is not sock:
                    break       # replaced by a newer connection
                else:
                    room.handle(pid, msg)
                room.broadcast()
            except RuleError as e:
                sock.send({"t": "error", "msg": str(e)})
            except (ValueError, TypeError, KeyError) as e:
                sock.send({"t": "error", "msg": f"Bad message: {e}"})
    except TimeoutError:
        sock.abort()      # it would never take what we still have to say
    except (ConnectionError, EOFError, ValueError):
        pass  # dropped, or not speaking WebSocket properly
    finally:
        beat.cancel()
        if pid is not None and room.clients.get(pid) is sock:
            room.leave(pid)
        sock.close()


async def heartbeat(sock):
    while True:
        await asyncio.sleep(PING)
        sock.ping()                  # answered even by a browser tab in the background
        sock.send({"t": "ping"})     # for the game itself, which doesn't see the other one


def load_pages(folder):
    """The browser version, if this copy of the server has one. Big files are stored gzipped."""
    for file in folder.iterdir() if folder.is_dir() else []:
        name = file.name.removesuffix(".gz")
        body = file.read_bytes()
        # Search engines shouldn't send strangers to somebody's private server.
        head = [f'ETag: "{hashlib.sha256(body).hexdigest()[:20]}"', "Cache-Control: no-cache",
                "X-Robots-Tag: noindex"]
        if name != file.name:
            head.append("Content-Encoding: gzip")
        pages["/" + name] = (TYPES.get(Path(name).suffix, "application/octet-stream"), head, body)
    if "/index.html" in pages:
        pages["/"] = pages["/index.html"]


def answer(writer, status, kind="text/plain; charset=utf-8", head=(), body=b""):
    lines = [f"HTTP/1.1 {status}", f"Content-Type: {kind}", f"Content-Length: {len(body)}",
             "Connection: close", *head]
    writer.write("\r\n".join(lines + ["", ""]).encode() + body)


async def serve_client(reader, writer):
    try:
        async with asyncio.timeout(QUIET):
            request = await reader.readline()
            if request.startswith(b"{"):      # up to 0.1.0-beta.2 the game spoke bare JSON
                writer.write(json.dumps({"t": "error", "msg": "Your game is too old for this server. "
                                         "Get the newest version."}).encode() + b"\n")
                return
            method, target, _ = request.decode("latin-1").split()
            headers = {}
            while (line := (await reader.readline()).decode("latin-1").strip()) and len(headers) < 100:
                key, _, value = line.partition(":")
                headers[key.lower()] = value.strip()
        if headers.get("upgrade", "").lower() == "websocket" and "sec-websocket-key" in headers:
            writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                          f"Sec-WebSocket-Accept: {accept_key(headers['sec-websocket-key'])}\r\n\r\n").encode())
            await play(Socket(reader, writer))
            return
        page = pages.get(target.split("?")[0])
        if method != "GET":
            answer(writer, "405 Method Not Allowed")
        elif page is None:
            answer(writer, "404 Not Found", body=b"Nothing here." if pages else
                   b"The game server is running, but this copy has no browser version.")
        elif headers.get("if-none-match", "").removeprefix("W/") == page[1][0].removeprefix("ETag: "):
            writer.write("\r\n".join(["HTTP/1.1 304 Not Modified", *page[1], "Connection: close", "", ""]).encode())
        else:
            answer(writer, "200 OK", page[0], page[1], page[2])
        await writer.drain()
    except (ConnectionError, TimeoutError, ValueError):
        pass
    finally:
        writer.close()


async def main():
    global password
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=7777)
    ap.add_argument("--password-file", type=Path,
                    help="only players who know the password in this file can open a lobby")
    ap.add_argument("--web", type=Path, default=Path(__file__).resolve().parent / "web",
                    help="folder with the browser version")
    args = ap.parse_args()
    if args.password_file:
        try:
            password = args.password_file.read_text(encoding="utf-8").strip()
        except (OSError, ValueError) as e:
            ap.error(f"cannot read the password file: {e}")
        if not password:
            ap.error("the password file is empty")
    load_pages(args.web)
    server = await asyncio.start_server(serve_client, args.host, args.port)
    print(f"Wizard server listening on {args.host}:{args.port}, "
          + ("password needed to open a lobby" if password else "no password, anyone can open a lobby")
          + ("" if pages else ", no browser version"), flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
