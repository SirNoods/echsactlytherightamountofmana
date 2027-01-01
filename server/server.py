#!/usr/bin/env python3
"""Tiny game server: newline-delimited JSON over TCP, standard library only."""
import argparse
import asyncio
import json
import secrets

from rules import DATA, Game, RuleError, clean_born, clean_look

game = Game()
clients = {}   # pid -> StreamWriter
tokens = {}    # secret token -> pid, for reconnecting
timed = None   # the last spell that got a reaction timer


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


def join(msg, writer):
    pid = tokens.get(str(msg.get("token", "")))
    if pid and pid not in clients and any(p.pid == pid for p in game.players):
        token = msg["token"]
        game.player(pid).connected = True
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
    send(writer, {"t": "welcome", "pid": pid, "token": token, "defs": DATA["cards"]})
    return pid


def handle(pid, msg):
    kind = msg.get("t")
    if kind == "start":
        game.start(msg.get("supply"), msg.get("return_mana", True), msg.get("teams", False),
                   msg.get("react", 5))
    elif kind == "look":
        game.player(pid).look = clean_look(msg.get("look"))
    elif kind == "lobby":
        game.to_lobby()
    else:
        game.act(pid, msg)


async def serve_client(reader, writer):
    pid = None
    try:
        while line := await reader.readline():
            try:
                msg = json.loads(line)
                if not isinstance(msg, dict):
                    raise ValueError("not an object")
                if pid is None:
                    if msg.get("t") == "join":
                        pid = join(msg, writer)
                else:
                    handle(pid, msg)
                broadcast()
            except RuleError as e:
                send(writer, {"t": "error", "msg": str(e)})
            except (ValueError, TypeError, KeyError) as e:
                send(writer, {"t": "error", "msg": f"Bad message: {e}"})
    except (ConnectionError, ValueError):
        pass  # dropped, or a line over the size limit
    finally:
        if pid is not None and clients.get(pid) is writer:
            del clients[pid]
            if game.phase == "lobby":
                game.remove_player(pid)
            else:
                game.player(pid).connected = False
                if not clients:          # everyone left: reset for next time
                    game.__init__()
                    tokens.clear()
            broadcast()
        writer.close()


async def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=7777)
    args = ap.parse_args()
    server = await asyncio.start_server(serve_client, args.host, args.port)
    print(f"Wizard server listening on {args.host}:{args.port}", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
