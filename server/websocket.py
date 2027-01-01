"""Just enough WebSocket (RFC 6455) for short text messages over asyncio streams."""
import asyncio
import base64
import hashlib
import json

LIMIT = 1 << 16      # nobody has more than that to say at once
TEXT, CLOSE, PING, PONG = 1, 8, 9, 10


def accept_key(key):
    return base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()


class Socket:
    def __init__(self, reader, writer, limit=LIMIT):
        self.reader, self.writer, self.limit = reader, writer, limit
        self.begun = b""     # the parts so far of a message sent in pieces

    def send(self, obj):
        self._frame(TEXT, json.dumps(obj).encode())

    def ping(self):
        self._frame(PING, b"")

    def _frame(self, kind, body):
        if self.writer.is_closing():
            return
        n = len(body)
        size = bytes([n]) if n < 126 else b"\x7e" + n.to_bytes(2) if n < 1 << 16 else b"\x7f" + n.to_bytes(8)
        self.writer.write(bytes([0x80 | kind]) + size + body)

    async def receive(self):
        """The next message, None once the other side says goodbye, or "" for a sign of life."""
        while True:
            first, second = await self.reader.readexactly(2)
            kind, n = first & 15, second & 127
            if n > 125:
                n = int.from_bytes(await self.reader.readexactly(2 if n == 126 else 8))
            if n + len(self.begun) > self.limit:
                raise ValueError("message too long")
            mask = await self.reader.readexactly(4) if second & 128 else b""
            body = await self.reader.readexactly(n)
            if mask:
                pad = (mask * (n // 4 + 1))[:n]
                body = (int.from_bytes(body) ^ int.from_bytes(pad)).to_bytes(n)
            if kind == CLOSE:
                self._frame(CLOSE, body)
                return None
            if kind == PING:
                self._frame(PONG, body)
            if kind in (PING, PONG):
                return ""
            self.begun += body
            if first & 128:
                message, self.begun = self.begun, b""
                return message.decode()

    def dismiss(self, obj):
        """Say why, and hang up a moment later: Godot drops what it hasn't read by then."""
        self.send(obj)
        asyncio.get_running_loop().call_later(1, self.close)

    def close(self):
        if not self.writer.is_closing():
            self._frame(CLOSE, b"")
            self.writer.close()

    def abort(self):
        self.writer.transport.abort()
