import asyncio
from contextlib import asynccontextmanager

import pytest

from unhinged import config
from unhinged.bot import Bot
from unhinged.fakenode import FakeNode, key_for
from unhinged.store import Store

TEST = "#unhinged-test"
ADMIN = key_for("Boss").hex()


def make_config(**bot):
    cfg = config.Config()
    cfg.channels = {TEST: config.ChannelCfg(probability=1.0, cooldown=0.0, max_exchanges=100),
                    "Public": config.ChannelCfg(probability=0.0)}
    cfg.bot.live, cfg.bot.admins = True, [ADMIN]
    cfg.bot.delay_min, cfg.bot.delay_max = 0.0, 0.02
    cfg.limits.min_gap, cfg.limits.max_per_minute, cfg.limits.user_cooldown = 0.0, 60, 0.0
    for key, value in bot.items():
        setattr(cfg.bot, key, value)
    return config.validate(cfg)


async def until(check, timeout=6.0):
    for _ in range(int(timeout / 0.02)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out waiting")


def note(bot, text):
    """What the bot decided about the latest message with this text."""
    rows = [m for m in bot.store.messages(500) if m["dir"] == "in" and m["text"] == text]
    return rows[-1]["note"] if rows else None


@pytest.fixture
def rig():
    """Start a bot on a fake USB radio: `async with rig(cfg) as (bot, node)`."""
    @asynccontextmanager
    async def start(cfg=None, node=None, store=None, before=None):
        cfg = cfg or make_config()
        node = node or FakeNode(contacts=("Boss", "Randy"))
        if before:
            before(node)
        cfg.radio.port = node.open_pty()
        bot = Bot(cfg, store or Store(":memory:"))
        bot.guard.FAST = 0          # tests answer faster than people do
        task = asyncio.create_task(bot.run())
        bot.task = task
        try:
            await until(lambda: bot.radio.connected and not bot.radio._backlog or task.done())
            yield bot, node
        finally:
            bot.stopped.set()
            await asyncio.wait_for(task, 15)
            node.close()
    return start
