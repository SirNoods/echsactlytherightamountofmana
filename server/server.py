#!/usr/bin/env python3
"""Tiny game server: newline-delimited JSON over TCP, standard library only."""
import argparse
import asyncio
import hmac
import json
import secrets
from pathlib import Path

from rules import DATA, Game, RuleError, clean_born, clean_look

PROTOCOL = 3     # raise it, here and in main.gd, when old and new versions can't play together
QUIET = 20       # seconds without a word (clients ping every 3) before someone counts as gone
KEEP = 300       # seconds an abandoned match waits for somebody to come back

game = Game()
password = ""    # empty: anyone may join
clients = {}   # pid -> StreamWriter
tokens = {}    # secret token -> pid, for reconnecting
timed = None   # the last spell that got a reaction timer
cleanup = None   # running while nobody is connected to a match


def send(writer, obj):
    if not writer.is_closing():
        writer.write((json.dumps(obj) + "\n").encode())


def broadcast():
    start_timer()
    for pid, writer in clients.items():
        send(writer, game.view(pid))


def start_timer():
    """Bystanders only get a few seconds to jump in on each spell."""
    global timed
    pend = game.pending
    if not pend or pend is timed or not pend["watching"]:
        return
    timed = pend

    def time_up():
        if game.pending is pend:
            game.expire(pend["n"])
            broadcast()
    asyncio.get_running_loop().call_later(game.react + 1, time_up)


def forget():
    """Start afresh, for whoever comes next."""
    game.__init__()
    tokens.clear()


def check_door(msg):
    if msg.get("protocol") != PROTOCOL:
        raise RuleError("Your game and the server are different versions. Get the newest of both.")
    if password and not hmac.compare_digest(str(msg.get("password", "")).encode(), password.encode()):
        raise RuleError("Wrong password." if msg.get("password") else "This server needs a password.")


def join(msg, writer):
    global cleanup
    pid = tokens.get(str(msg.get("token", "")))
    if pid and any(p.pid == pid for p in game.players):
        token = msg["token"]
        game.player(pid).connected = True
        if pid in clients:      # a dead connection we had not noticed yet, or a second window
            send(clients[pid], {"t": "replaced", "msg": "You joined from another window. "
                                "To play twice, use two names."})
            clients[pid].close()
    else:
        name = str(msg.get("name", "")).strip()[:12] or "Wizard"
        pid = game.add_player(name)
        for old in [t for t, i in tokens.items() if i == pid]:
            del tokens[old]
        token = secrets.token_hex(16)
        tokens[token] = pid
    game.player(pid).look = clean_look(msg.get("look"))
    game.player(pid).born = clean_born(msg.get("born"))
    clients[pid] = writer
    if cleanup:
        cleanup.cancel()
        cleanup = None
    send(writer, {"t": "welcome", "pid": pid, "token": token, "defs": DATA["cards"],
                  "protocol": PROTOCOL})
    return pid


def handle(pid, msg):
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


def leave(pid):
    global cleanup
    del clients[pid]
    if game.phase == "lobby":
        game.remove_player(pid)
    else:
        game.player(pid).connected = False
    if not clients:
        if game.phase == "playing":      # maybe the server's own connection hiccuped
            cleanup = asyncio.get_running_loop().call_later(KEEP, forget)
        else:
            forget()
    broadcast()


async def serve_client(reader, writer):
    pid = None
    try:
        while line := await asyncio.wait_for(reader.readline(), QUIET):
            try:
                msg = json.loads(line)
                if not isinstance(msg, dict):
                    raise ValueError("not an object")
                if pid is None:
                    if msg.get("t") != "join":
                        break       # nothing else counts before that, not even a ping
                    try:
                        check_door(msg)
                    except RuleError as e:
                        await asyncio.sleep(1)      # slows down guessing
                        send(writer, {"t": "error", "msg": str(e)})
                        break
                    pid = join(msg, writer)
                elif clients.get(pid) is not writer:
                    break       # replaced by a newer connection
                elif msg.get("t") == "ping":
                    send(writer, {"t": "pong"})
                    continue
                else:
                    handle(pid, msg)
                broadcast()
            except RuleError as e:
                send(writer, {"t": "error", "msg": str(e)})
            except (ValueError, TypeError, KeyError) as e:
                send(writer, {"t": "error", "msg": f"Bad message: {e}"})
    except TimeoutError:
        writer.transport.abort()      # it would never take what we still have to say
    except (ConnectionError, ValueError):
        pass  # dropped, or a line over the size limit
    finally:
        if pid is not None and clients.get(pid) is writer:
            leave(pid)
        writer.close()


async def main():
    global password
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=7777)
    ap.add_argument("--password-file", type=Path,
                    help="only let in players who know the password in this file")
    args = ap.parse_args()
    if args.password_file:
        try:
            password = args.password_file.read_text(encoding="utf-8").strip()
        except (OSError, ValueError) as e:
            ap.error(f"cannot read the password file: {e}")
        if not password:
            ap.error("the password file is empty")
    server = await asyncio.start_server(serve_client, args.host, args.port)
    print(f"Wizard server listening on {args.host}:{args.port}, "
          + ("password needed" if password else "no password, anyone can join"), flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
