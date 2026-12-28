"""A pretend MeshCore companion radio that speaks the real wire protocol.

It runs behind a pseudo-terminal (looks like a USB serial port) or a TCP port,
so simulations and tests go through exactly the code used with real hardware.
Frame layouts follow examples/companion_radio/MyMesh.cpp in the MeshCore firmware.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import struct
import time
import tty

PUBLIC_KEY = bytes.fromhex("8b3387e9c5cdea6ac9e5edbaa115cd72")  # the published "Public" channel key


def key_for(name: str) -> bytes:
    return hashlib.sha256(name.encode()).digest()


class FakeNode:
    MAX_CHANNELS = 8

    def __init__(self, name="UNHINGED.EXE", channels=("Public", "#unhinged-test"), contacts=()):
        self.name = name
        self.key = key_for("node:" + name)
        self.sf, self.bw, self.cr, self.freq, self.power = 10, 250.0, 5, 869.525, 20
        self.channels = [(c, PUBLIC_KEY if c == "Public" else key_for(c)[:16]) for c in channels]
        self.channels += [("", bytes(16))] * (self.MAX_CHANNELS - len(self.channels))
        self.contacts: dict[str, bytes] = {c: key_for(c) for c in contacts}
        self.queue: list[bytes] = []
        self.sent: list[tuple[str, str]] = []       # (channel name or "@contact", text as heard on air)
        self.adverts = 0
        self.rx_air = 0
        self.clock = int(time.time()) - 5000
        self.silent = False                         # simulate frozen firmware
        self.on_air = None                          # callback(channel, text) for everything transmitted
        self._buf = b""
        self._write = None
        self._cleanup = None

    # -- transports
    def open_pty(self) -> str:
        self.master, slave = os.openpty()
        tty.setraw(slave)
        os.set_blocking(self.master, False)
        path, loop, master = os.ttyname(slave), asyncio.get_running_loop(), self.master

        def readable():
            try:
                self._feed(os.read(master, 4096))
            except BlockingIOError:
                pass
            except OSError:
                loop.remove_reader(master)

        def cleanup():
            loop.remove_reader(master)
            os.close(master)
            os.close(slave)

        loop.add_reader(master, readable)
        self._write = lambda data: os.write(master, data)
        self._cleanup = cleanup
        self._buf = b""
        return path

    async def open_tcp(self, port: int = 0) -> int:
        async def client(reader, writer):
            self._write, self._writer, self._buf = writer.write, writer, b""
            while data := await reader.read(4096):
                self._feed(data)
            writer.close()

        self._server = await asyncio.start_server(client, "127.0.0.1", port)
        self._cleanup = self._server.close
        return self._server.sockets[0].getsockname()[1]

    def unplug(self):
        if self._cleanup:
            self._cleanup()
        writer = getattr(self, "_writer", None)
        if writer:
            writer.close()
        self._write = self._cleanup = self._writer = None

    close = unplug

    # -- things happening on the mesh
    def hear(self, channel: str, sender: str, text: str, timestamp: int | None = None):
        idx = [n for n, _ in self.channels].index(channel)
        body = f"{sender}: {text}".encode()[:160]
        self._enqueue(struct.pack("<BbBBBBBI", 17, 24, 0, 0, idx, 2, 0, timestamp or int(time.time())) + body)

    def hear_dm(self, contact: str, text: str, timestamp: int | None = None):
        head = struct.pack("<BbBB", 16, 24, 0, 0) + self.contacts[contact][:6]
        self._enqueue(head + struct.pack("<BBI", 255, 0, timestamp or int(time.time())) + text.encode()[:160])

    def _enqueue(self, frame: bytes):
        if len(self.queue) < 16:
            self.queue.append(frame)
        if self._write and not self.silent:
            self._reply(b"\x83")

    # -- companion protocol
    def _reply(self, frame: bytes):
        self._write(b">" + len(frame).to_bytes(2, "little") + frame)

    def _feed(self, data: bytes):
        self._buf += data
        while True:
            start = self._buf.find(b"<")
            if start < 0:
                self._buf = b""
                return
            self._buf = self._buf[start:]
            if len(self._buf) < 3:
                return
            size = int.from_bytes(self._buf[1:3], "little")
            if len(self._buf) < 3 + size:
                return
            frame, self._buf = self._buf[3:3 + size], self._buf[3 + size:]
            if frame and not self.silent:
                self._handle(frame)

    def _contact(self, name: str) -> bytes:
        return (b"\x03" + self.contacts[name] + bytes([1, 0, 255]) + bytes(64)
                + name.encode()[:31].ljust(32, b"\0") + struct.pack("<IiiI", int(time.time()), 0, 0, int(time.time())))

    def _handle(self, f: bytes):
        ok, bad = b"\x00", b"\x01"
        code = f[0]
        if code == 1:       # APP_START
            self._reply(b"\x05" + bytes([1, self.power, 22]) + self.key + bytes(8) + bytes(4)
                        + struct.pack("<IIBB", round(self.freq * 1000), round(self.bw * 1000), self.sf, self.cr)
                        + self.name.encode())
        elif code == 22:    # DEVICE_QUERY
            self._reply(bytes([13, 13, 50, self.MAX_CHANNELS]) + bytes(4) + b"10 Dec 2026\0"
                        + b"Fake Radio".ljust(40, b"\0") + b"v-sim".ljust(20, b"\0") + b"\0\0")
        elif code == 2:     # SEND_TXT_MSG
            who = [n for n, k in self.contacts.items() if k[:6] == f[7:13]]
            if not who or len(f) - 13 > 160:
                return self._reply(bad + b"\x02")
            self._transmit("@" + who[0], f[13:])
            self._reply(b"\x06\x00" + b"ACK!" + struct.pack("<I", 1000))
        elif code == 3:     # SEND_CHANNEL_TXT_MSG: the firmware silently cuts long text
            if f[2] >= self.MAX_CHANNELS or not self.channels[f[2]][0]:
                return self._reply(bad + b"\x02")
            self._transmit(self.channels[f[2]][0], (self.name + ": ").encode() + f[7:])
            self._reply(ok)
        elif code == 4:     # GET_CONTACTS
            self._reply(b"\x02" + struct.pack("<I", len(self.contacts)))
            for name in self.contacts:
                self._reply(self._contact(name))
            self._reply(b"\x04" + struct.pack("<I", 1))
        elif code == 5:
            self._reply(b"\x09" + struct.pack("<I", self.clock))
        elif code == 6:
            wanted = int.from_bytes(f[1:5], "little")
            if wanted < self.clock:
                return self._reply(bad + b"\x06")
            self.clock = wanted
            self._reply(ok)
        elif code == 7:
            self.adverts += 1
            self._reply(ok)
        elif code == 8:
            self.name = f[1:32].decode()
            self._reply(ok)
        elif code == 10:    # SYNC_NEXT_MESSAGE
            self._reply(self.queue.pop(0) if self.queue else b"\x0a")
        elif code == 11:
            freq, bw, self.sf, self.cr = struct.unpack("<IIBB", f[1:11])
            self.freq, self.bw = freq / 1000, bw / 1000
            self._reply(ok)
        elif code == 12:
            self.power = f[1]
            self._reply(ok)
        elif code == 20:
            self._reply(b"\x0c" + struct.pack("<HII", 4100, 12, 1024))
        elif code == 31:
            if f[1] >= self.MAX_CHANNELS:
                return self._reply(bad + b"\x02")
            name, secret = self.channels[f[1]]
            self._reply(bytes([18, f[1]]) + name.encode().ljust(32, b"\0") + secret)
        elif code == 32:
            self.channels[f[1]] = (f[2:34].split(b"\0")[0].decode(), f[34:50])
            self._reply(ok)
        elif code == 56 and f[1] == 1:
            self._reply(b"\x18\x01" + struct.pack("<hbbII", -110, -70, 24, len(self.sent), self.rx_air))
        elif code in (14, 15):
            self._reply(ok)
        elif code == 19:
            pass            # reboot: the real one just drops off the bus
        else:
            self._reply(bad + b"\x01")

    def _transmit(self, where: str, raw: bytes):
        text = raw[:160].decode("utf-8", "replace")
        self.sent.append((where, text))
        if self.on_air:
            self.on_air(where, text)
