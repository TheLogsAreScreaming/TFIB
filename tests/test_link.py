"""Losing the radio in every way we could think of."""
import asyncio
import os
import random

import pytest
from conftest import TEST, make_config, until

from unhinged import radio as radio_module
from unhinged.bot import Bot
from unhinged.fakenode import FakeNode
from unhinged.radio import Radio, RadioError, pick_port
from unhinged.store import Store


@pytest.fixture(autouse=True)
def quick_retries(monkeypatch):
    monkeypatch.setattr(random, "uniform", lambda a, b: a if a > 0.5 else 0.05)


async def running(cfg):
    bot = Bot(cfg, Store(":memory:"))
    bot.guard.FAST = 0
    return bot, asyncio.create_task(bot.run())


async def stop(bot, task, node):
    bot.stopped.set()
    await asyncio.wait_for(task, 15)
    node.close()


async def test_usb_unplugged_and_plugged_back_in(tmp_path):
    node, cfg, port = FakeNode(), make_config(), tmp_path / "ttyUSB0"
    os.symlink(node.open_pty(), port)
    cfg.radio.port = str(port)
    bot, task = await running(cfg)
    await until(lambda: bot.radio.connected and not bot.radio._backlog)
    node.unplug()
    port.unlink()
    await until(lambda: not bot.radio.connected, 10)
    os.symlink(node.open_pty(), port)
    await until(lambda: bot.radio.connected and not bot.radio._backlog, 20)
    assert bot.radio.reconnects == 1
    node.hear(TEST, "Dave", "still alive?")
    await until(lambda: len(node.sent) == 1)
    await stop(bot, task, node)


async def test_starts_before_the_radio_is_plugged_in(tmp_path):
    node, cfg, port = FakeNode(), make_config(), tmp_path / "ttyUSB0"
    cfg.radio.port = str(port)
    bot, task = await running(cfg)
    await until(lambda: bot.radio.error)
    os.symlink(node.open_pty(), port)
    await until(lambda: bot.radio.connected, 20)
    await stop(bot, task, node)


async def test_frozen_firmware_is_noticed(monkeypatch):
    monkeypatch.setattr(Radio, "PUMP_EVERY", 0.1)
    monkeypatch.setattr(Radio, "HEALTH_EVERY", 0.1)
    node, cfg = FakeNode(), make_config()
    cfg.radio.port = node.open_pty()
    bot, task = await running(cfg)
    await until(lambda: bot.radio.connected)
    bot.radio.mc.default_timeout = 0.2
    node.silent = True
    await until(lambda: not bot.radio.connected, 10)
    node.silent = False
    await until(lambda: bot.radio.connected, 30)
    await stop(bot, task, node)


async def test_tcp_companion():
    node, cfg = FakeNode(), make_config()
    cfg.radio.transport, cfg.radio.host = "tcp", "127.0.0.1"
    cfg.radio.tcp_port = await node.open_tcp()
    bot, task = await running(cfg)
    await until(lambda: bot.radio.connected and not bot.radio._backlog)
    node.hear(TEST, "Dave", "hello over wifi")
    await until(lambda: len(node.sent) == 1)
    await stop(bot, task, node)


def test_port_choice(monkeypatch):
    def ports(*names):
        found = [type("P", (), {"device": n, "vid": 0x303A}) for n in names]
        monkeypatch.setattr(radio_module.list_ports, "comports", lambda: found)
    ports("/dev/ttyACM0")
    assert pick_port("auto") == "/dev/ttyACM0" and pick_port("/dev/x") == "/dev/x"
    ports("/dev/ttyACM0", "/dev/ttyACM1")
    with pytest.raises(RadioError, match="several"):
        pick_port("auto")
    ports()
    with pytest.raises(RadioError, match="no USB radio"):
        pick_port("auto")


async def test_waits_for_a_port_another_program_is_using():
    node, cfg = FakeNode(), make_config()
    cfg.radio.port = node.open_pty()
    other = await asyncio.create_subprocess_exec("sleep", "60", stdin=os.open(cfg.radio.port, os.O_RDWR | os.O_NOCTTY))
    bot, task = await running(cfg)
    await until(lambda: "another program" in bot.radio.error, 10)
    assert not bot.radio.connected
    other.kill()
    await other.wait()
    await until(lambda: bot.radio.connected, 20)
    await stop(bot, task, node)
