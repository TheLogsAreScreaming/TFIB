"""The link to the MeshCore companion radio: connect, listen, send, recover."""

from __future__ import annotations

import asyncio
import fcntl
import logging
import os
import random
import subprocess
import termios
import time
from dataclasses import dataclass

from meshcore import EventType, MeshCore
from serial.tools import list_ports

from .airtime import packet_len, time_on_air
from .config import RadioCfg

log = logging.getLogger("unhinged.radio")

# USB vendors found on common MeshCore boards
VENDORS = {0x303A: "Espressif", 0x10C4: "Silicon Labs CP210x", 0x1A86: "WCH CH34x", 0x239A: "Adafruit/RAK nRF52",
           0x1915: "Nordic", 0x2886: "Seeed", 0x0403: "FTDI"}
CHAT_CONTACT = 1
TXT_PLAIN = 0


class RadioError(RuntimeError):
    pass


@dataclass
class Incoming:
    text: str
    timestamp: int
    channel: str | None = None      # channel name, or None for a DM
    contact: dict | None = None     # DM sender (their key is authenticated by the firmware)
    prefix: str = ""
    backlog: bool = False           # was queued while the bot was away
    snr: float | None = None
    hops: int | None = None


def candidate_ports() -> list:
    return [p for p in list_ports.comports() if p.vid in VENDORS]


def pick_port(wanted: str) -> str:
    if wanted != "auto":
        return wanted
    found = candidate_ports()
    if len(found) == 1:
        return found[0].device
    if not found:
        raise RadioError("no USB radio found (set radio.port if yours is not detected)")
    raise RadioError("several USB devices found, set radio.port to one of: " + ", ".join(p.device for p in found))


def port_users(port: str) -> list[int]:
    """Other programs holding this port. Two readers would steal each other's bytes."""
    names = {port, port.replace("/dev/cu.", "/dev/tty.")}     # macOS gives each port two names
    try:
        out = subprocess.run(["lsof", "-t", *(n for n in names if os.path.exists(n))],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []       # no lsof: carry on without the check
    return [int(pid) for pid in out.split() if int(pid) != os.getpid()]


class Radio:
    PUMP_EVERY = 30.0       # also poll, in case a "message waiting" push gets lost
    HEALTH_EVERY = 60.0
    MAX_TIMEOUTS = 3

    def __init__(self, cfg: RadioCfg, on_message):
        self.cfg, self.on_message = cfg, on_message
        self.mc: MeshCore | None = None
        self.connected = False
        self.error = ""
        self.device: dict = {}
        self.channels: dict[int, str] = {}
        self.radio_stats: dict = {}
        self.busy = 0.0             # percent of recent time the radio was receiving
        self.reconnects = -1
        self._lock = asyncio.Lock()
        self._wake = asyncio.Event()
        self._lost = asyncio.Event()
        self._backlog = True
        self._timeouts = 0
        self._air_mark: tuple[float, int] | None = None
        self._stale_contacts = False

    # -- state
    @property
    def info(self) -> dict:
        return self.mc.self_info if self.mc else {}

    @property
    def name(self) -> str:
        return self.info.get("name", "")

    @property
    def contacts(self) -> dict:
        return self.mc.contacts if self.mc else {}

    def airtime(self, text: str, dm: bool = False) -> float:
        i = self.info
        body = len(text.encode()) + (0 if dm else len(self.name.encode()) + 2)
        return time_on_air(packet_len(body, dm), i.get("radio_sf") or 10, i.get("radio_bw") or 250.0,
                           i.get("radio_cr") or 5)

    # -- connection supervisor
    async def run(self):
        """Stay connected forever, retrying with growing, jittered waits."""
        attempt = 0
        while True:
            started = time.monotonic()
            try:
                await self._session()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.error = str(exc) or type(exc).__name__
                log.warning("radio link down: %s", self.error)
            finally:
                self.connected = False
                await self._close()
            attempt = 1 if time.monotonic() - started > 60 else attempt + 1
            wait = min(60, 2 ** min(attempt, 6)) * random.uniform(0.5, 1.0)
            log.info("reconnecting in %.0f s", wait)
            await asyncio.sleep(wait)

    async def _close(self):
        mc, self.mc = self.mc, None
        if mc:
            try:
                await asyncio.wait_for(mc.disconnect(), 10)
            except Exception as exc:
                log.debug("disconnect: %s", exc)
            finally:
                mc.stop()

    async def _session(self):
        self._lost.clear()
        self._wake.clear()
        self._backlog, self._timeouts, self._air_mark = True, 0, None
        if self.cfg.transport == "tcp":
            where = f"{self.cfg.host}:{self.cfg.tcp_port}"
            self.mc = await asyncio.wait_for(MeshCore.create_tcp(self.cfg.host, self.cfg.tcp_port), 30)
        else:
            where = pick_port(self.cfg.port)
            if os.path.exists(where) and (pids := await asyncio.to_thread(port_users, where)):
                raise RadioError(f"another program is using {where} (process {pids[0]}), waiting for it to finish")
            self.mc = await asyncio.wait_for(MeshCore.create_serial(where, self.cfg.baud), 60)
            self._claim()
        if self.mc is None:
            raise RadioError(f"no answer on {where} - is it running USB companion firmware?")

        # Plain (non-async) callbacks run inside the dispatcher, in arrival order.
        self.mc.subscribe(EventType.CHANNEL_MSG_RECV, self._on_channel)
        self.mc.subscribe(EventType.CONTACT_MSG_RECV, self._on_dm)
        self.mc.subscribe(EventType.MESSAGES_WAITING, lambda e: self._wake.set())
        self.mc.subscribe(EventType.DISCONNECTED, lambda e: self._lost.set())
        for kind in (EventType.ADVERTISEMENT, EventType.NEW_CONTACT, EventType.PATH_UPDATE):
            self.mc.subscribe(kind, self._mark_contacts)

        self.device = await self.cmd("send_device_query")
        await self._sync_clock()
        await self.cmd("get_contacts")
        await self.load_channels()
        self.connected, self.error = True, ""
        self.reconnects += 1
        log.info("connected to %s on %s (%s, firmware %s)", self.name, where,
                 self.device.get("model", "?"), self.device.get("ver", "?"))
        tasks = [asyncio.create_task(c) for c in (self._pump(), self._health(), self._lost.wait())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
            raise RadioError("connection lost")
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    def _claim(self):
        """Ask the system to refuse other programs that try to open our port."""
        try:
            fcntl.ioctl(self.mc.connection_manager.connection.transport.serial.fileno(), termios.TIOCEXCL)
        except (AttributeError, OSError) as exc:
            log.debug("could not claim the port: %s", exc)

    async def _pump(self):
        while True:
            if self._stale_contacts:
                self._stale_contacts = False
                await self.cmd("get_contacts")
            while True:
                self._wake.clear()
                async with self._lock:
                    event = await self.mc.commands.get_msg()
                self._count(event)
                if event.type in (EventType.NO_MORE_MSGS, EventType.ERROR):
                    break
            if event.type == EventType.NO_MORE_MSGS:
                self._backlog = False
            try:
                await asyncio.wait_for(self._wake.wait(), self.PUMP_EVERY)
            except asyncio.TimeoutError:
                pass

    async def _health(self):
        while True:
            try:
                self.radio_stats = await self.cmd("get_stats_radio")
                heard = self.radio_stats["rx_air_secs"]
                now = time.monotonic()
                if self._air_mark and heard >= self._air_mark[1]:
                    self.busy = 100 * (heard - self._air_mark[1]) / (now - self._air_mark[0])
                self._air_mark = (now, heard)
            except RadioError as exc:   # old firmware has no stats; silence is counted in _count
                log.debug("stats: %s", exc)
            await asyncio.sleep(self.HEALTH_EVERY)

    async def _sync_clock(self):
        """Move the radio clock forward if it is behind. The firmware refuses to go back."""
        try:
            theirs = (await self.cmd("get_time")).get("time", 0)
            if time.time() - theirs > 30:
                await self.cmd("set_time", int(time.time()))
                log.info("radio clock corrected")
        except RadioError as exc:
            log.warning("could not set the radio clock: %s", exc)

    # -- commands
    def _count(self, event):
        reason = event.payload.get("reason") if event.is_error() and isinstance(event.payload, dict) else None
        if reason in ("timeout", "no_event_received"):
            self._timeouts += 1
            if self._timeouts >= self.MAX_TIMEOUTS:
                log.warning("radio stopped answering")
                self._lost.set()
        else:
            self._timeouts = 0

    async def cmd(self, name: str, *args):
        """Run one library command at a time; replies carry no request ids."""
        async with self._lock:
            if self.mc is None:
                raise RadioError("radio is not connected")
            event = await getattr(self.mc.commands, name)(*args)
        if event is None:
            raise RadioError(f"{name}: no answer")
        self._count(event)
        if event.is_error():
            p = event.payload
            raise RadioError(f"{name}: {p.get('code_string') or p.get('reason') or p.get('error') or 'refused'}")
        return event.payload

    async def refresh_info(self):
        await self.cmd("send_appstart")

    async def load_channels(self):
        found = {}
        for idx in range(self.device.get("max_channels", 8)):
            try:
                ch = await self.cmd("get_channel", idx)
            except RadioError:
                if self._lost.is_set():
                    raise
                break
            if ch["channel_name"]:
                found[idx] = ch["channel_name"]
        self.channels = found

    async def add_channel(self, name: str, secret: bytes | None = None) -> int:
        if name in self.channels.values():
            raise RadioError(f"channel {name} is already on the radio")
        free = [i for i in range(self.device.get("max_channels", 8)) if i not in self.channels]
        if not free:
            raise RadioError("no free channel slots")
        await self.cmd("set_channel", free[0], name, secret)
        await self.load_channels()
        return free[0]

    async def remove_channel(self, name: str):
        await self.cmd("set_channel", self.channel_index(name), "", bytes(16))
        await self.load_channels()

    def channel_index(self, name: str) -> int:
        for idx, known in self.channels.items():
            if known == name:
                return idx
        raise RadioError(f"channel {name} is not on the radio")

    async def send_channel(self, name: str, text: str):
        await self.cmd("send_chan_msg", self.channel_index(name), text)

    async def send_dm(self, contact: dict, text: str):
        await self.cmd("send_msg", contact, text)

    # -- incoming
    def _mark_contacts(self, event):
        self._stale_contacts = True
        self._wake.set()

    def _hops(self, p):
        return None if p.get("path_len") in (None, 255) else p["path_len"]

    def _on_channel(self, event):
        p = event.payload
        name = self.channels.get(p["channel_idx"])
        if name is not None and p.get("txt_type") == TXT_PLAIN:
            self.on_message(Incoming(p["text"], p["sender_timestamp"], channel=name, backlog=self._backlog,
                                     snr=p.get("SNR"), hops=self._hops(p)))

    def _on_dm(self, event):
        p = event.payload
        if p.get("txt_type") != TXT_PLAIN:
            return      # repeater CLI output and room server posts
        # Only six key bytes arrive. If two contacts share them, trust neither.
        match = [c for k, c in self.contacts.items() if k.startswith(p["pubkey_prefix"])]
        contact = match[0] if len(match) == 1 else None
        if contact and contact.get("type") != CHAT_CONTACT:
            return
        self.on_message(Incoming(p["text"], p["sender_timestamp"], contact=contact, prefix=p["pubkey_prefix"],
                                 backlog=self._backlog, snr=p.get("SNR"), hops=self._hops(p)))
