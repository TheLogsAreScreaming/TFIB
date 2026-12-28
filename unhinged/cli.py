"""Command line: see `unhinged --help`."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import fcntl
import json
import logging
import os
import random
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from importlib.resources import files
from pathlib import Path

from . import __version__, config
from .bot import Bot
from .brain import Brain, combinations
from .content import PERSONAS
from .fakenode import FakeNode
from .radio import Radio, RadioError, candidate_ports
from .store import Store
from .web import Panel, panel_token

log = logging.getLogger("unhinged")


def notify(message: str):
    """Tell systemd we are alive (does nothing when not run by systemd)."""
    address = os.environ.get("NOTIFY_SOCKET")
    if not address:
        return
    if address[0] == "@":
        address = "\0" + address[1:]
    with contextlib.suppress(OSError), socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.connect(address)
        sock.send(message.encode())


async def heartbeat():
    """If the event loop ever hangs, these stop and systemd restarts us."""
    while True:
        notify("WATCHDOG=1")
        await asyncio.sleep(30)


async def run_bot(cfg, store):
    bot = Bot(cfg, store)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, bot.stopped.set)
    panel = None
    if cfg.panel.enabled:
        panel = Panel(bot)
        try:
            await panel.start()
        except OSError as exc:      # a busy port is no reason to leave the mesh in peace
            log.error("panel could not start: %s", exc)
    if bot.settings.halted:
        log.critical("emergency shutdown is still active: listening only. Run `unhinged resume` to clear it.")
    elif not bot.settings.live:
        log.warning("dry run: replies are decided and logged but NOT transmitted. Go live from the panel or config.")
    beat = asyncio.create_task(heartbeat())
    notify("READY=1")
    try:
        await bot.run()
    finally:
        notify("STOPPING=1")
        beat.cancel()
        if panel:
            panel.close()


SCRIPT = [
    ("Public", "KJ7ABC", "good morning mesh"),
    ("#unhinged-test", "Dave", "can anyone hear me?"),
    ("#unhinged-test", "Priya", "just put a new antenna on the roof, 8 dBi"),
    ("#unhinged-test", "WeatherBot", "Current temp 14C wind 5 kt"),
    ("#unhinged-test", "Dave", "why does my node keep rebooting?"),
    ("#unhinged-test", "Sam", "!roast"),
    ("#unhinged-test", "Marge", "the raccoons stole my sandwich again"),
    ("#unhinged-test", "Priya", "!conspiracy"),
    ("#unhinged-test", "Lee", "!optout"),
    ("#unhinged-test", "Lee", "unhinged, you still there?"),
    ("#unhinged-test", "Sam", "battery is at 3.4 volts, is that bad?"),
    ("#unhinged-test", "Marge", "i think meshtastic was easier"),
    ("#unhinged-test", "Dave", "mayday, my mate fell, he is injured"),
    ("#unhinged-test", "Sam", "unhinged say something"),
]


async def simulate(personality, profanity):
    """A scripted chat through a fake radio: real protocol, nothing on air."""
    cfg = config.parse(files("unhinged").joinpath("config.example.toml").read_text())
    cfg.bot.live, cfg.bot.personality, cfg.bot.profanity = True, personality, profanity
    cfg.bot.delay_min, cfg.bot.delay_max = 0.05, 0.2
    cfg.limits.min_gap, cfg.limits.max_per_minute = 0, 60
    node = FakeNode()
    cfg.radio.port = node.open_pty()
    store = Store(":memory:")
    store.set("set:channels", {"#unhinged-test": {"cooldown": 0.0, "profanity": profanity}})
    bot = Bot(cfg, store)
    node.on_air = lambda where, text: print(f"    {where:<16} >> {text}")
    task = asyncio.create_task(bot.run())
    while not bot.radio.connected and not task.done():
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.3)
    try:
        for channel, who, text in SCRIPT:
            print(f"    {channel:<16} {who}: {text}")
            node.hear(channel, who, text)
            for _ in range(100):
                await asyncio.sleep(0.03)
                last = [m for m in store.messages(3) if m["dir"] == "in"][-1:]
                if last and last[0]["text"] == text and last[0]["note"] not in ("", "replying"):
                    break
            if last and last[0]["note"] != "replied":
                print(f"    {'':<16} -- silent: {last[0]['note']}")
    finally:
        bot.stopped.set()
        await task
        node.close()
    count, used = store.tx_since(3600)
    print(f"\n{count} simulated transmissions, {used:.1f} s of airtime at SF{node.sf}/{node.bw:.0f} kHz. Nothing was on air.")


async def demo(port):
    """The whole app, panel included, on a fake radio with a few chatty locals."""
    cfg = config.parse(files("unhinged").joinpath("config.example.toml").read_text())
    cfg.bot.live, cfg.panel.port = True, port
    cfg.bot.delay_min, cfg.bot.delay_max, cfg.limits.min_gap = 1.0, 4.0, 3.0
    node, store = FakeNode(contacts=("Dave", "Priya")), Store(":memory:")
    cfg.radio.port = node.open_pty()
    print(f"Demo on a fake radio. Open http://127.0.0.1:{port}/#token={panel_token(store)}  (Ctrl-C to stop)", flush=True)

    async def locals_():
        lines = [line for line in SCRIPT if not line[2].startswith(("mayday", "!opt"))]
        while True:
            for line in lines:
                await asyncio.sleep(random.uniform(4, 9))
                node.hear(*line)

    chatter = asyncio.create_task(locals_())
    try:
        await run_bot(cfg, store)
    finally:
        chatter.cancel()
        node.close()


def ask_panel(cfg, store, action=None):
    """Talk to a running bot through its panel. Returns None if there is none."""
    path, body = ("/api/action", json.dumps({"action": action}).encode()) if action else ("/api/state", None)
    request = urllib.request.Request(f"http://{cfg.panel.host}:{cfg.panel.port}{path}", data=body,
                                     headers={"X-Token": panel_token(store)})
    try:
        with urllib.request.urlopen(request, timeout=5) as answer:
            return json.load(answer)
    except (OSError, ValueError):
        return None


def panel_url(cfg, store) -> str:
    return f"http://{cfg.panel.host}:{cfg.panel.port}/#token={panel_token(store)}"


def open_app(cfg, store, home: Path, path: Path, browser: bool) -> int:
    """Start the bot in the background if needed, then show its panel."""
    if not cfg.panel.enabled:
        print("the panel is switched off in the config", file=sys.stderr)
        return 1
    if not ask_panel(cfg, store):
        with open(home / "unhinged.log", "ab") as out:
            subprocess.Popen([sys.executable, "-m", "unhinged", "-c", str(path), "run"], cwd=home,
                             stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)
        for _ in range(60):
            time.sleep(0.25)
            if ask_panel(cfg, store):
                break
        else:
            print(f"the bot did not start, see {home / 'unhinged.log'}", file=sys.stderr)
            return 1
    if browser:
        webbrowser.open(panel_url(cfg, store))
    else:
        print(panel_url(cfg, store))
    return 0


async def doctor(cfg):
    """Check the radio without transmitting anything."""
    radio = Radio(cfg.radio, lambda msg: None)
    task = asyncio.create_task(radio.run())
    try:
        for _ in range(400):
            if radio.connected or radio.error:
                break
            await asyncio.sleep(0.1)
        if not radio.connected:
            print(f"FAILED: {radio.error or 'timed out'}")
            return 1
        i = radio.info
        print(f"Radio     {i['name']} ({radio.device.get('model')}, firmware {radio.device.get('ver')})")
        print(f"Key       {i['public_key']}")
        print(f"Settings  {i['radio_freq']} MHz, {i['radio_bw']} kHz, SF{i['radio_sf']}, CR{i['radio_cr']}, {i['tx_power']} dBm")
        print(f"Contacts  {len(radio.contacts)}")
        for name in sorted(set(cfg.channels) | set(radio.channels.values())):
            print(f"Channel   {name}: {'on' if name in radio.channels.values() else 'NOT ON'} radio, "
                  f"{'allowlisted' if name in cfg.channels else 'ignored by the bot'}")
        print("Nothing was transmitted.")
        return 0
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="unhinged", description="UNHINGED.EXE, a chaos bot for MeshCore")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("-c", "--config", type=Path, default=os.environ.get("UNHINGED_CONFIG"),
                        help="config file (default: config.toml in the data folder)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="write a config file to edit")
    sub.add_parser("run", help="run the bot (a dry run until you set live = true)")
    for name, text in (("simulate", "scripted chat on a fake radio, nothing transmitted"),
                       ("chat", "talk to the bot in this terminal"), ("say", "print some sample lines")):
        p = sub.add_parser(name, help=text)
        p.add_argument("-p", "--personality", choices=config.PERSONALITIES, default="random")
        p.add_argument("--profanity", type=int, choices=range(4), default=1)
        if name == "say":
            p.add_argument("-n", type=int, default=10)
    p = sub.add_parser("demo", help="try the bot and its panel on a fake radio")
    p.add_argument("--port", type=int, default=8737)
    sub.add_parser("ports", help="list USB radios")
    sub.add_parser("doctor", help="check the radio without transmitting (stop the bot first)")
    p = sub.add_parser("open", help="start the bot in the background and open its panel")
    p.add_argument("--print", action="store_true", help="print the panel link instead of opening a browser")
    sub.add_parser("stop", help="quit the bot running in the background")
    sub.add_parser("panel-url", help="print the private link to the control panel")
    sub.add_parser("resume", help="clear an emergency shutdown")
    sub.add_parser("reset-overrides", help="forget changes made from the panel or by DM")
    args = parser.parse_args(argv)

    home = config.home()
    path = Path(args.config or home / "config.toml")
    if args.command == "say":
        brain = Brain()
        for _ in range(args.n):
            print(brain.reply("", args.personality, args.profanity))
        return 0
    if args.command == "chat":
        brain = Brain()
        print(f"{combinations(args.profanity):,} possible lines. Ctrl-D to leave.")
        with contextlib.suppress(EOFError, KeyboardInterrupt):
            while True:
                who = brain.pick_persona(args.personality)
                print(f"[{PERSONAS[who]['title']}] {brain.reply(input('> '), who, args.profanity)}")
        return 0
    if args.command == "simulate":
        asyncio.run(simulate(args.personality, args.profanity))
        return 0
    if args.command == "demo":
        asyncio.run(demo(args.port))
        return 0
    if args.command == "ports":
        found = candidate_ports()
        for p in found:
            print(f"{p.device}  {p.description}  {p.vid:04x}:{p.pid:04x}")
        print("" if found else "no USB radios found", end="" if found else "\n")
        return 0
    if args.command == "init":
        if path.exists():
            print(f"{path} already exists, leaving it alone")
            return 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(files("unhinged").joinpath("config.example.toml").read_text(), encoding="utf-8")
        print(f"wrote {path}")
        return 0

    try:
        cfg = config.load(path)
    except config.ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    logging.basicConfig(level=cfg.log.level.upper(), stream=sys.stderr,
                        format="%(levelname)s %(name)s: %(message)s" if os.environ.get("JOURNAL_STREAM")
                        else "%(asctime)s %(levelname)s %(name)s: %(message)s")
    if args.command == "doctor":
        try:
            return asyncio.run(doctor(cfg))
        except RadioError as exc:
            print(f"FAILED: {exc}")
            return 1
    store = Store(home / "state.db")
    try:
        if args.command == "panel-url":
            print(panel_url(cfg, store))
        elif args.command == "open":
            return open_app(cfg, store, home, path, browser=not args.print)
        elif args.command == "stop":
            stopped = ask_panel(cfg, store, "quit")
            print("stopped" if stopped else "the bot is not running")
        elif args.command == "resume":
            store.set("halted", False)
            print("cleared. If the service is stopped, start it: sudo systemctl start unhinged")
        elif args.command == "reset-overrides":
            config.Settings(cfg, store).reset()
            print("back to the config file")
        else:
            with open(home / "run.lock", "w") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    print("the bot is already running", file=sys.stderr)
                    return 1
                asyncio.run(run_bot(cfg, store))
    finally:
        store.close()
    return 0
