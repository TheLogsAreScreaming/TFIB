"""The control panel: one page and a small JSON API, no dependencies."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import math
import secrets
from importlib.resources import files

from .bot import Bot, Denied
from .brain import POST_KINDS
from .config import PERSONALITIES, ConfigError
from .radio import RadioError

log = logging.getLogger("unhinged.web")
MAX_BODY = 16384
HEADERS = ("Cache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nX-Frame-Options: DENY\r\n"
           "Referrer-Policy: no-referrer\r\nContent-Security-Policy: default-src 'none'; connect-src 'self'; "
           "style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'\r\n")


def panel_token(store) -> str:
    token = store.get("panel_token")
    if not token:
        token = secrets.token_urlsafe(24)
        store.set("panel_token", token)
    return token


def _num(value, low, high, name):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ConfigError(f"{name} must be between {low} and {high}")
    return value


def _text(value, name, max_bytes):
    if not isinstance(value, str) or not value.strip() or len(value.encode()) > max_bytes:
        raise ConfigError(f"{name} must be 1 to {max_bytes} bytes of text")
    return value.strip()


class Panel:
    def __init__(self, bot: Bot):
        self.bot, self.token = bot, panel_token(bot.store)
        self.page = files("unhinged").joinpath("panel.html").read_bytes()
        self.server: asyncio.Server | None = None

    async def start(self):
        cfg = self.bot.cfg.panel
        self.server = await asyncio.start_server(self._client, cfg.host, cfg.port, limit=MAX_BODY)
        self.port = self.server.sockets[0].getsockname()[1]
        log.info("panel on http://%s:%s (get the link with `unhinged panel-url`)", cfg.host, self.port)

    def close(self):
        if self.server:
            self.server.close()

    async def _client(self, reader, writer):
        try:
            status, kind, body = await asyncio.wait_for(self._serve(reader), 60)
            writer.write(f"HTTP/1.1 {status}\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\n"
                         f"Connection: close\r\n{HEADERS}\r\n".encode() + body)
            await asyncio.wait_for(writer.drain(), 10)
        except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ValueError):
            pass
        finally:
            writer.close()

    async def _serve(self, reader):
        head = (await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)).decode("latin-1")
        first, *lines = head.split("\r\n")
        method, path, _ = first.split(" ", 2)
        headers = {k.strip().lower(): v.strip() for k, _, v in (h.partition(":") for h in lines)}
        if method == "GET" and path == "/":
            return "200 OK", "text/html; charset=utf-8", self.page

        def answer(status, data):
            return status, "application/json", json.dumps(data).encode()

        # The token travels in a custom header, so other websites cannot make a browser send it.
        if not hmac.compare_digest(headers.get("x-token", "").encode(), self.token.encode()):
            return answer("401 Unauthorized", {"error": "wrong or missing panel token"})
        if method == "GET" and path == "/api/state":
            return answer("200 OK", self.bot.state())
        if method == "POST" and path == "/api/action":
            size = int(headers.get("content-length", 0))
            if not 0 < size <= MAX_BODY:
                return answer("413 Content Too Large", {"error": "bad request size"})
            try:
                data = json.loads(await asyncio.wait_for(reader.readexactly(size), 10))
                if not isinstance(data, dict):
                    raise ConfigError("expected an object")
                return answer("200 OK", {"ok": True, "result": await self.act(data)})
            except (Denied, RadioError, ConfigError, ValueError, KeyError) as exc:
                missing = isinstance(exc, KeyError)
                return answer("400 Bad Request", {"error": f"missing {exc}" if missing else str(exc)})
            except Exception:
                log.exception("panel action failed")
                return answer("500 Internal Server Error", {"error": "internal error, see the log"})
        return answer("404 Not Found", {"error": "not found"})

    async def act(self, d: dict):
        bot, radio, settings = self.bot, self.bot.radio, self.bot.settings
        action = d.get("action")

        # bot
        if action == "set":
            settings.set(d["key"], d["value"])
            if d["key"] == "muted" and d["value"]:
                bot.pending.clear()
        elif action == "channel":
            settings.set_channel(_text(d["name"], "channel name", 31), d["changes"])
        elif action == "sample":
            persona = d.get("personality") or settings.personality
            if persona not in PERSONALITIES or not isinstance(d.get("text", ""), str):
                raise ConfigError("bad sample request")
            return bot.brain.reply(d.get("text", "")[:200], persona, settings.profanity, bot.limit("sample"))
        elif action == "draft":     # writes a post for the operator; sends nothing
            kind, channel = d.get("kind", "surprise"), d.get("channel")
            if kind not in POST_KINDS or not isinstance(channel, (str, type(None))):
                raise ConfigError("bad draft request")
            rules = settings.channel(channel) if channel else None      # None too if the bot is off there
            rules = rules or settings
            return bot.brain.post(kind, rules.personality, rules.profanity, bot.limit(channel))
        elif action == "kill":
            bot.halt()
            bot._spawn(self._stop_soon())
        elif action == "quit":
            bot._spawn(self._stop_soon())
        elif action == "resume":
            bot.store.set("halted", False)

        # MeshCore: messaging
        elif action == "send":
            text = _text(d["text"], "message", 160)
            if d.get("contact"):
                contact = radio.contacts.get(d["contact"])
                if not contact:
                    raise ConfigError("unknown contact")
                return await bot.transmit(text, contact=contact)
            return await bot.transmit(text, channel=_text(d["channel"], "channel", 32))
        elif action == "advert":
            await bot.advert(d.get("flood") is True)

        # MeshCore: channels and contacts
        elif action == "add_channel":
            name, secret = _text(d["name"], "channel name", 31), d.get("secret") or ""
            if name.startswith("#"):
                if secret:
                    raise ConfigError("# channels get their key from their name, leave the key empty")
                key = None
            else:
                key = bytes.fromhex(secret)
                if len(key) != 16:
                    raise ConfigError("a private channel needs its 32-digit hex key")
            await radio.add_channel(name, key)
        elif action == "remove_channel":
            await radio.remove_channel(d["name"])
        elif action in ("reset_path", "remove_contact"):
            if d["contact"] not in radio.contacts:
                raise ConfigError("unknown contact")
            await radio.cmd(action, d["contact"])
            if action == "remove_contact":
                radio.contacts.pop(d["contact"], None)

        # MeshCore: node settings
        elif action == "node_name":
            await radio.cmd("set_name", _text(d["name"], "node name", 31))
            await radio.refresh_info()
        elif action == "tx_power":
            most = radio.info.get("max_tx_power") or 22
            await radio.cmd("set_tx_power", int(_num(d["dbm"], 1, most, "TX power")))
            await radio.refresh_info()
        elif action == "radio":
            await radio.cmd("set_radio", _num(d["freq"], 150, 2500, "frequency (MHz)"),
                            _num(d["bw"], 7, 500, "bandwidth (kHz)"), int(_num(d["sf"], 5, 12, "spreading factor")),
                            int(_num(d["cr"], 5, 8, "coding rate")))
            await radio.refresh_info()
        elif action == "coords":
            await radio.cmd("set_coords", _num(d["lat"], -90, 90, "latitude"), _num(d["lon"], -180, 180, "longitude"))
            await radio.refresh_info()
        elif action == "battery":
            return await radio.cmd("get_bat")
        elif action == "reboot":
            await radio.cmd("reboot")
        else:
            raise ConfigError(f"unknown action {action!r}")
        return None

    async def _stop_soon(self):
        await asyncio.sleep(0.5)    # let the browser get its answer
        self.bot.stopped.set()
