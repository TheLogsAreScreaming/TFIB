"""The bot: decides whether to answer, what with, and whether it may transmit."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import random
import re
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from . import content
from .ai import Ai
from .airtime import MAX_TEXT_LEN, channel_text_limit
from .brain import Brain, combinations
from .config import PERSONALITIES, Config, ConfigError, Settings
from .radio import Incoming, Radio, RadioError
from .safety import ascii_only, blocked, is_emergency

log = logging.getLogger("unhinged.bot")

HELP = "!roast !wisdom !conspiracy !invent !motivate !fact !lesson !drama | !optout = I ignore you, !optin = undo"
MAX_PENDING = 5
STALE_AFTER = 180.0     # a joke this late is not a joke


class Denied(RuntimeError):
    """The transmit gate said no."""


@dataclass
class Job:
    msg: Incoming
    sender: str         # display name
    who: str            # identity used for cooldowns and opt-outs
    text: str
    row: int
    due: float
    born: float
    category: str | None = None
    fixed: str | None = None        # an exact reply (help, opt-out notices)
    summoned: bool = False


class LoopGuard:
    """Stops two bots from entertaining each other until the batteries die."""

    FAST = 2.5          # nobody types a reply this quickly
    FAST_STRIKES = 3
    REPEATS = 3

    def __init__(self, cfg, clock=time.monotonic):
        self.cfg, self.clock = cfg, clock
        self.names = [re.compile(p, re.I) for p in cfg.ignore_names]
        self.replies = defaultdict(deque)
        self.fast = defaultdict(deque)
        self.texts = defaultdict(deque)
        self.benched: dict[str, float] = {}
        self.offences: dict[str, int] = defaultdict(int)
        self.last_sent: dict[str, float] = {}
        self.said = deque(maxlen=50)

    def _trim(self, q):
        now = self.clock()
        while q and now - q[0][0] > self.cfg.window:
            q.popleft()
        return q

    def _bench(self, who: str, why: str) -> str:
        length = min(self.cfg.bench * 2 ** self.offences[who], 86400)
        self.offences[who] += 1
        self.benched[who] = self.clock() + length
        for q in (self.replies, self.fast, self.texts):
            q.pop(who, None)
        log.info("benched a sender for %.0f s: %s", length, why)
        return why

    def check(self, who: str, name: str, chat: str, text: str, max_exchanges: int) -> str | None:
        """Record a message; return a reason to ignore it, or None."""
        now = self.clock()
        if any(p.search(name) for p in self.names):
            return "looks like a bot (name)"
        if self.benched.get(who, 0) > now:
            return "benched"
        if len(text) >= 20 and any(text in s or s in text for s in self.said):
            return "echo of my own message"
        if now - self.last_sent.get(chat, -1e9) < self.FAST:
            self.fast[who].append((now,))
            if len(self._trim(self.fast[who])) >= self.FAST_STRIKES:
                return self._bench(who, "answers faster than a human")
        self.texts[who].append((now, text.casefold()))
        if sum(t == text.casefold() for _, t in self._trim(self.texts[who])) >= self.REPEATS:
            return self._bench(who, "repeats the same message")
        if len(self._trim(self.replies[who])) >= max_exchanges:
            return self._bench(who, "too many back-and-forths")
        return None

    def sent(self, who: str | None, chat: str, text: str):
        now = self.clock()
        self.last_sent[chat] = now
        if len(text) >= 20:
            self.said.append(text)
        if who:
            self.replies[who].append((now,))


class Bot:
    def __init__(self, cfg: Config, store, rng: random.Random | None = None):
        self.cfg, self.store = cfg, store
        self.settings = Settings(cfg, store)
        self.rng = rng or random.Random()
        self.brain = Brain(store.spoken(), self.rng)
        self.ai = Ai(cfg.ai, store)
        self.guard = LoopGuard(cfg.guard)
        self.radio = Radio(cfg.radio, self.on_message)
        self.pending: list[Job] = []
        self.stopped = asyncio.Event()
        self.started = time.time()
        self.counts = defaultdict(int)
        self.triggers = [re.compile(rf"(?<!\w){re.escape(t)}(?!\w)", re.I) for t in cfg.bot.triggers]
        self._cooldown: dict[str, float] = {}
        self._quiet: dict[str, float] = {}      # channel -> silent until
        self._roasted: dict[str, float] = {}
        self._history = defaultdict(lambda: deque(maxlen=8))
        self._new_job = asyncio.Event()
        self._tx = asyncio.Lock()
        self._tasks: set[asyncio.Task] = set()

    async def run(self):
        """Run until halted. Any crash here ends the process; systemd restarts it."""
        tasks = [asyncio.create_task(c) for c in (self.radio.run(), self._worker(), self.stopped.wait())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    def _spawn(self, coro):
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # -- incoming -----------------------------------------------------------
    def on_message(self, msg: Incoming):
        try:
            self._handle(msg)
        except Exception:
            log.exception("could not handle a message")

    def _handle(self, msg: Incoming):
        source = f"c:{msg.channel}" if msg.channel else f"d:{msg.prefix}"
        digest = hashlib.sha256(f"{source}|{msg.timestamp}|{msg.text}".encode()).hexdigest()
        if not self.store.first_sight(digest):
            self.counts["duplicates"] += 1
            return
        self.counts["heard"] += 1

        if msg.channel:
            name, sep, text = msg.text.partition(": ")
            if not sep:
                name, text = "?", msg.text
            chat, who = msg.channel, "n:" + name.strip().casefold()
        else:
            name = msg.contact["adv_name"] if msg.contact else msg.prefix
            text, chat, who = msg.text, "@" + name, "k:" + msg.prefix
        text = text.strip()
        row = self.store.log("in", chat, name, text)

        def skip(why):
            self.store.annotate(row, why)
            log.debug("[%s] ignored: %s", chat, why)

        # Admin DMs work even when muted, halted or catching up on old messages.
        if msg.contact and text.startswith("!") and msg.contact["public_key"].lower() in self.cfg.bot.admins:
            if self._admin(msg, text, row):
                return

        command = text[1:].split()[0].casefold() if text.startswith("!") and len(text) > 1 and text[1].isalpha() else None
        if msg.channel:
            if msg.channel not in self.settings.channels():
                return skip("channel not on the allowlist")
            rules = self.settings.channel(msg.channel)
            if rules is None:
                return skip("channel switched off")
            if name.strip().casefold() == self.radio.name.casefold():
                return skip("that's me")
        else:
            rules = None

        # Opt-out is honoured before anything else, including from the backlog.
        if command in ("optout", "optin"):
            changed = self.store.set_optout(who, command == "optout")
            if command == "optout":
                self.pending = [j for j in self.pending if j.who != who]
            # Toggling back and forth must not become a way to make the bot talk.
            if not changed or msg.backlog or time.monotonic() - self._cooldown.get("opt:" + who, -1e9) < 60:
                return skip(command)
            self._cooldown["opt:" + who] = time.monotonic()
            if command == "optout":
                reply = "Done. You no longer exist to me. !optin if you miss the abuse."
            else:
                reply = "Welcome back. I kept your chair warm and your dignity cold."
            return self._queue(Job(msg, name, who, text, row, 0, 0, fixed=reply, summoned=True), skip)
        if is_emergency(text):
            self._quiet[chat] = time.monotonic() + self.cfg.guard.emergency_quiet
            self.pending = [j for j in self.pending if self._chat(j.msg) != chat]
            log.warning("[%s] possible emergency: staying quiet", chat)
            return skip("possible emergency: staying quiet")
        if self._quiet.get(chat, 0) > time.monotonic():
            return skip("quiet after a possible emergency")
        if self.store.opted_out(who):
            return skip("opted out")

        self._history[chat].append(text)
        if msg.backlog:
            return skip("old message from while I was away")
        if self.settings.muted or self.settings.halted:
            return skip("muted")
        if not msg.channel:
            if not self.cfg.bot.reply_to_dms:
                return skip("DM replies are off")
            if msg.contact is None:
                return skip("DM from an unknown contact")

        most = rules.max_exchanges if rules else self.cfg.guard.max_exchanges
        if why := self.guard.check(who, name, chat, text, most):
            return skip(why)
        wait = rules.cooldown if rules else min(self.cfg.limits.user_cooldown, 10)
        if time.monotonic() - self._cooldown.get(who, -1e9) < wait:
            return skip("cooldown")

        known = command in content.COMMANDS or command in ("help", "chaos")
        mentioned = self.cfg.bot.always_answer_mentions and self._mentions(text)
        summoned = bool(known or mentioned or not msg.channel)
        if not summoned:
            if text.startswith("!"):
                return skip("someone else's command")
            if self.cfg.limits.busy_percent and self.radio.busy > self.cfg.limits.busy_percent:
                return skip(f"channel busy ({self.radio.busy:.0f}%)")
            if self.rng.random() >= rules.probability:
                return skip("rolled the dice, stayed quiet")

        job = Job(msg, name, who, text, row, 0, 0, category=content.COMMANDS.get(command), summoned=summoned,
                  fixed=HELP if command == "help" else None)
        if self._queue(job, skip):
            self._cooldown[who] = time.monotonic()

    def _mentions(self, text: str) -> bool:
        own = self.radio.name
        return bool(own and own.casefold() in text.casefold()) or any(t.search(text) for t in self.triggers)

    @staticmethod
    def _chat(msg: Incoming) -> str:
        return msg.channel or "@" + (msg.contact["adv_name"] if msg.contact else msg.prefix)

    def _queue(self, job: Job, skip) -> bool:
        if len(self.pending) >= MAX_PENDING:
            skip("too many replies waiting")
            return False
        job.born = time.monotonic()
        job.due = job.born + self.rng.uniform(self.cfg.bot.delay_min, self.cfg.bot.delay_max)
        self.pending.append(job)
        self.store.annotate(job.row, "replying")
        self._new_job.set()
        return True

    # -- replying -----------------------------------------------------------
    async def _worker(self):
        while True:
            now = time.monotonic()
            job = min(self.pending, key=lambda j: j.due, default=None)
            if job is None or job.due > now:
                self._new_job.clear()
                try:
                    await asyncio.wait_for(self._new_job.wait(), None if job is None else job.due - now)
                except asyncio.TimeoutError:
                    pass
                continue
            wait = self._pace()
            if wait > 0 and now + wait - job.born < STALE_AFTER:
                await asyncio.sleep(min(wait, 5))   # short naps, so opt-outs and mutes still land
                continue
            self.pending.remove(job)
            try:
                await self._answer(job)
            except (Denied, RadioError) as exc:
                self.store.annotate(job.row, f"no reply: {exc}")
                log.info("[%s] no reply: %s", self._chat(job.msg), exc)
            except Exception:
                self.store.annotate(job.row, "no reply: internal error")
                log.exception("reply failed")

    async def _answer(self, job: Job):
        if time.monotonic() - job.born > STALE_AFTER:
            raise Denied("too late to be funny")
        self._check_gate(bot=True)
        text = job.fixed or await self.compose(job.text, job.msg.channel, job.who, job.category)
        # Things can change while the API is thinking.
        if self.store.opted_out(job.who) and not job.fixed:
            raise Denied("opted out")
        if self._quiet.get(self._chat(job.msg), 0) > time.monotonic():
            raise Denied("quiet after a possible emergency")
        await self.transmit(text, channel=job.msg.channel, contact=job.msg.contact, bot=True, who=job.who)
        self.store.annotate(job.row, "replied")

    def limit(self, channel: str | None) -> int:
        """Most bytes one reply may use, given the firmware's cut-off."""
        room = channel_text_limit(self.radio.name) if channel else MAX_TEXT_LEN
        return min(self.cfg.bot.max_bytes, room)

    async def compose(self, text: str, channel: str | None = None, who: str = "", category: str | None = None) -> str:
        rules = self.settings.channel(channel) if channel else None
        persona = self.brain.pick_persona(rules.personality if rules else self.settings.personality)
        profanity = rules.profanity if rules else self.settings.profanity
        limit = self.limit(channel)
        # Nobody gets roasted twice in a row unless they ask for it.
        now = time.monotonic()
        roast_ok = now - self._roasted.get(who, -1e9) > 900
        if not category and self.rng.random() < self.cfg.ai.chance:
            history = list(self._history[channel])[:-1] if channel else []
            reply = await self.ai.reply(text, history, persona, profanity, limit)
            if reply and not blocked(reply) and reply not in self.brain.spoken:
                self._roasted[who] = now
                return reply
        reply = self.brain.reply(text, persona, profanity, limit, category, roast_ok)
        if roast_ok:
            self._roasted[who] = now
        return reply

    # -- the only way out ---------------------------------------------------
    def _check_gate(self, bot: bool):
        if self.settings.halted:
            raise Denied("emergency shutdown is active (run `unhinged resume`)")
        if bot and self.settings.muted:
            raise Denied("muted")
        if not self.radio.connected:
            raise Denied("radio not connected")

    def _pace(self) -> float:
        """Seconds until the next transmission is allowed by the gap and per-minute limits."""
        lim = self.cfg.limits
        wait = self.store.last_tx() + lim.min_gap - time.time()
        if self.store.tx_since(60)[0] >= lim.max_per_minute:
            wait = max(wait, 5.0)
        return min(max(wait, 0), 60)

    async def transmit(self, text: str, channel=None, contact=None, bot=False, who=None, last_words=False) -> str:
        """Every text the app sends goes through here. Returns "sent" or "dry run"."""
        chat = channel or "@" + contact["adv_name"]
        text = ascii_only(text) if bot else text.strip()
        if not text:
            raise Denied("nothing to send")
        limit = channel_text_limit(self.radio.name) if channel else MAX_TEXT_LEN
        if len(text.encode()) > limit:
            raise Denied(f"too long: {len(text.encode())} bytes, the firmware cuts off at {limit}")
        if bot and (why := blocked(text)):
            raise Denied(f"blocked by the safety filter ({why})")
        async with self._tx:
            if not last_words:
                self._check_gate(bot)
            cost = self.radio.airtime(text, dm=channel is None)
            used = self.store.tx_since(3600)[1]
            budget = 36 * self.cfg.limits.max_airtime_percent
            if used + cost > budget and not last_words:
                raise Denied(f"airtime budget used up ({used:.1f} of {budget:.0f} s this hour)")
            if bot and self._pace() > 0 and not last_words:
                raise Denied("sending too fast")
            live = self.settings.live
            # Charged before sending: a lost confirmation may still have gone out on air.
            # Dry runs are charged too, so a rehearsal shows the real pace.
            self.store.record_tx(cost)
            if live:
                if channel:
                    await self.radio.send_channel(channel, text)
                else:
                    await self.radio.send_dm(contact, text)
            if bot:
                self.store.record_spoken(text)
                self.brain.remember(text)
            self.guard.sent(who, chat, text)
            result = "sent" if live else "dry run"
            self.counts[result] += 1
            self._history[chat].append(text)
            self.store.log("out", chat, self.radio.name, text, result)
            log.info("[%s] %s (%.2f s): %s", chat, result, cost, text)
            return result

    # -- admin --------------------------------------------------------------
    def _admin(self, msg: Incoming, text: str, row: int) -> bool:
        """Handle an admin DM. Returns False if it is not an admin command."""
        verb, *args = text[1:].split() or [""]
        verb = verb.casefold()
        if verb not in ("kill", "mute", "unmute", "status", "mode", "profanity", "chance", "live", "dry"):
            return False
        # The radio can hand over an old DM again; a stale "unmute" must not be obeyed.
        key = "admin_ts:" + msg.contact["public_key"].lower()
        if verb != "kill":
            if msg.timestamp <= self.store.get(key, 0):
                self.store.annotate(row, "admin: stale timestamp")
                return True
            if msg.timestamp > time.time() + 86400:
                self.store.annotate(row, "admin: sender's clock is in the future")
                return True
            self.store.set(key, msg.timestamp)
        self.store.annotate(row, f"admin: {verb}")
        log.warning("admin command: %s", text)
        if verb == "kill":
            self.halt()
            self._spawn(self._last_words(msg.contact))
            return True
        try:
            reply = self._admin_reply(verb, args)
        except (ConfigError, ValueError, IndexError) as exc:
            reply = f"No: {exc}"[:140]
        self._spawn(self._admin_answer(msg.contact, reply))
        return True

    def _admin_reply(self, verb: str, args: list[str]) -> str:
        s = self.settings
        if verb in ("mute", "unmute"):
            s.set("muted", verb == "mute")
            if verb == "mute":
                self.pending.clear()
            return "Muted. The silence is deafening." if verb == "mute" else "Unmuted. You did this."
        if verb in ("live", "dry"):
            s.set("live", verb == "live")
            return "LIVE. May the mesh forgive us." if verb == "live" else "Dry run."
        if verb == "mode":
            if not args or args[0] not in PERSONALITIES:
                raise ConfigError("modes: " + " ".join(PERSONALITIES))
            s.set("personality", args[0])
            return f"Personality: {args[0]}"
        if verb == "profanity":
            if not args:
                raise ConfigError("!profanity 0-3")
            s.set("profanity", int(args[0]))
            return f"Profanity: {args[0]}"
        if verb == "chance":
            if len(args) < 2:
                raise ConfigError("!chance <channel> <0-100>")
            name = " ".join(args[:-1])
            if name not in s.channels():
                raise ConfigError(f"{name} is not on the allowlist")
            s.set_channel(name, {"probability": float(args[-1].rstrip("%")) / 100})
            return f"{name}: {args[-1].rstrip('%')}%"
        n, used = self.store.tx_since(3600)
        return (f"{'LIVE' if s.live else 'DRY'}{' MUTED' if s.muted else ''} {s.personality} p{s.profanity} | "
                f"1h: {n} tx {used:.1f}s | up {(time.time() - self.started) / 3600:.1f}h")

    async def _admin_answer(self, contact: dict, reply: str):
        for _ in range(12):
            if self._pace() == 0:
                break
            await asyncio.sleep(1)
        try:
            await self.transmit(reply, contact=contact)
        except (Denied, RadioError) as exc:
            log.warning("could not answer the admin: %s", exc)

    async def advert(self, flood: bool):
        """Announce this node to the mesh. Same gate as text: nothing leaves in a dry run."""
        self._check_gate(bot=False)
        if not self.settings.live:
            raise Denied("dry run: nothing is transmitted until the bot is live")
        await self.radio.cmd("send_advert", flood)

    def halt(self):
        """Emergency shutdown. Survives restarts until `unhinged resume`."""
        self.store.set("halted", True)
        self.pending.clear()
        self.counts["halts"] += 1
        log.critical("EMERGENCY SHUTDOWN")

    async def _last_words(self, contact: dict | None):
        """One short confirmation, then exit cleanly so systemd leaves us down."""
        try:
            if contact:
                await asyncio.wait_for(
                    self.transmit("Shut down. Restart needs `unhinged resume`.", contact=contact, last_words=True), 10)
        except Exception as exc:
            log.warning("no shutdown confirmation: %s", exc)
        finally:
            self.stopped.set()

    # -- panel --------------------------------------------------------------
    def state(self) -> dict:
        s, r = self.settings, self.radio
        count, used = self.store.tx_since(3600)
        rows = {}
        for name in sorted(set(s.channels()) | set(r.channels.values())):
            on = s.channel(name)
            rows[name] = {"on_radio": name in r.channels.values(), "listed": name in s.channels(),
                          "enabled": on is not None, "probability": on.probability if on else 0,
                          "profanity": on.profanity if on else None}
        info = {k: r.info.get(k) for k in ("name", "public_key", "radio_freq", "radio_bw", "radio_sf", "radio_cr",
                                           "tx_power", "max_tx_power", "adv_lat", "adv_lon")}
        # "last" uses our own clock (lastmod): other nodes' clocks are often wrong
        contacts = [{"name": c["adv_name"], "key": k, "type": c["type"], "last": c["lastmod"],
                     "hops": c["out_path_len"]} for k, c in r.contacts.items()]
        return {
            "connected": r.connected, "error": r.error, "reconnects": max(r.reconnects, 0),
            "live": s.live, "muted": s.muted, "halted": s.halted,
            "personality": s.personality, "profanity": s.profanity,
            "personalities": [[p, content.PERSONAS[p]["title"] if p in content.PERSONAS else "Randomized Personality"]
                              for p in PERSONALITIES],
            "limit": channel_text_limit(r.name) if r.name else MAX_TEXT_LEN,
            "airtime": {"sent": count, "used": round(used, 2), "budget": 36 * self.cfg.limits.max_airtime_percent,
                        "busy": round(r.busy, 1)},
            "counts": dict(self.counts), "pending": len(self.pending), "uptime": int(time.time() - self.started),
            "ai": self.ai.client is not None, "lines": combinations(s.profanity),
            "node": info, "device": {k: r.device.get(k) for k in ("model", "ver", "max_channels")},
            "stats": r.radio_stats, "channels": rows,
            "contacts": sorted(contacts, key=lambda c: -c["last"]),
            "messages": self.store.messages(150),
        }
