"""End to end: the real MeshCore library talking to a fake radio over a pseudo-USB port."""
import asyncio
import time

from conftest import TEST, make_config, note, until

from unhinged import config
from unhinged.bot import Bot
from unhinged.fakenode import FakeNode
from unhinged.store import Store


async def test_replies_and_never_gets_cut_off(rig):
    async with rig() as (bot, node):
        for n in range(12):
            node.hear(TEST, f"Person {n}", f"why does thing number {n} not work?")
            await until(lambda: len(bot.store.spoken()) == n + 1)
        for channel, heard in node.sent:
            assert channel == TEST and heard.startswith("UNHINGED.EXE: ")
            assert len(heard.encode()) < 160
        assert [h.removeprefix("UNHINGED.EXE: ") for _, h in node.sent] == bot.store.spoken()


async def test_long_node_name_shrinks_replies(rig):
    name = "A Very Long Node Name Indeed 31"
    async with rig(node=FakeNode(name)) as (bot, node):
        assert bot.limit(TEST) == 160 - 31 - 2
        for n in range(15):
            node.hear(TEST, f"P{n}", f"question {n}?")
            await until(lambda: len(bot.store.spoken()) == n + 1)
        assert [h.removeprefix(name + ": ") for _, h in node.sent] == bot.store.spoken()


async def test_who_gets_ignored(rig):
    node = FakeNode(channels=("Public", TEST, "#private"), contacts=("Boss",))
    async with rig(node=node) as (bot, node):
        cases = [("#private", "Dave", "hello there", "allowlist"), ("Public", "Dave", "nice day", "dice"),
                 (TEST, "WeatherBot", "14C", "bot"), (TEST, "UNHINGED.EXE", "me again", "that's me"),
                 ("Public", "Dave", "!weather", "someone else")]
        for channel, who, text, why in cases:
            node.hear(channel, who, text)
            await until(lambda: why in (note(bot, text) or ""))
        node.hear("Public", "Dave", "hey UNHINGED, wake up")     # a mention beats 0%
        await until(lambda: len(node.sent) == 1)
        node.hear("Public", "Erin", "!roast")
        await until(lambda: len(node.sent) == 2)


async def test_duplicates_answered_once(rig):
    async with rig() as (bot, node):
        for _ in range(3):
            node.hear(TEST, "Dave", "same packet", timestamp=1_800_000_000)
        await until(lambda: node.sent and bot.counts["duplicates"] == 2)
        await asyncio.sleep(0.2)
        assert len(node.sent) == 1


async def test_dry_run_transmits_nothing(rig):
    async with rig(make_config(live=False)) as (bot, node):
        node.hear(TEST, "Dave", "hello")
        await until(lambda: note(bot, "hello") == "replied")
        assert node.sent == [] and bot.store.messages()[-1]["note"] == "dry run"
        node.hear_dm("Boss", "!live")
        await until(lambda: any(w == "@Boss" for w, _ in node.sent))
        node.hear(TEST, "Dave", "hello again")
        await until(lambda: any(w == TEST for w, _ in node.sent))


async def test_old_messages_are_not_answered_after_connecting(rig):
    def queue(node):
        for n in range(5):
            node.hear(TEST, "Dave", f"old {n}")
    async with rig(before=queue) as (bot, node):
        await until(lambda: "away" in (note(bot, "old 4") or ""))
        node.hear(TEST, "Dave", "new one")
        await until(lambda: len(node.sent) == 1)


async def test_optout(rig):
    async with rig() as (bot, node):
        node.hear(TEST, "Lee", "!optout")
        await until(lambda: len(node.sent) == 1)
        node.hear(TEST, "Lee", "unhinged are you there")
        await until(lambda: note(bot, "unhinged are you there") == "opted out")
        for n in range(4):      # flip-flopping must not make the bot chatter
            node.hear(TEST, "Lee", "!optin" if n % 2 == 0 else "!optout", timestamp=1_800_000_000 + n)
        await asyncio.sleep(0.4)
        assert len(node.sent) == 1


async def test_emergency_silences_channel(rig):
    async with rig() as (bot, node):
        node.hear(TEST, "Lee", "!optout")
        await until(lambda: len(node.sent) == 1)
        node.hear(TEST, "Lee", "mayday, he is not breathing")    # counts even from someone opted out
        node.hear(TEST, "Dave", "unhinged !roast")
        await until(lambda: "emergency" in (note(bot, "unhinged !roast") or ""))
        assert len(node.sent) == 1


async def test_airtime_budget_is_a_hard_stop(rig):
    cfg = make_config()
    cfg.limits.max_airtime_percent = 0.05       # 1.8 seconds an hour
    async with rig(cfg) as (bot, node):
        for n in range(12):
            node.hear(TEST, f"P{n}", f"message {n}")
            await until(lambda: note(bot, f"message {n}") not in (None, "", "replying"))
        assert bot.store.tx_since(3600)[1] <= 1.8
        assert 0 < len(node.sent) < 12 and "airtime" in note(bot, "message 11")


async def test_min_gap_spaces_transmissions(rig):
    cfg = make_config()
    cfg.limits.min_gap = 0.7
    async with rig(cfg) as (bot, node):
        times = []
        node.on_air = lambda *_: times.append(time.monotonic())
        for n in range(3):
            node.hear(TEST, f"P{n}", f"message {n}")
        await until(lambda: len(times) == 3)
        assert min(b - a for a, b in zip(times, times[1:])) >= 0.65


async def test_two_bots_do_not_talk_forever():
    """The nightmare: two copies, 100% reply chance, names the filter does not know."""
    bots, nodes, tasks = [], [FakeNode("Alice"), FakeNode("Mallory")], []
    for node in nodes:
        cfg = make_config()
        cfg.channels[TEST].max_exchanges = 6
        cfg.radio.port = node.open_pty()
        bot = Bot(cfg, Store(":memory:"))
        bot.guard.FAST = 0      # prove the exchange cap alone is enough
        bots.append(bot)
        tasks.append(asyncio.create_task(bot.run()))
    for a, b in (nodes, nodes[::-1]):
        a.on_air = lambda ch, text, a=a, b=b: b.hear(ch, a.name, text.removeprefix(a.name + ": "))
    await until(lambda: all(b.radio.connected and not b.radio._backlog for b in bots))
    nodes[0].hear(TEST, "Human", "hello bots")
    count = lambda: sum(len(n.sent) for n in nodes)
    before = -1
    while count() != before:            # any guard may end it: exchange cap, echo or repeats
        before = count()
        assert before <= 16
        await asyncio.sleep(1)
    assert 1 <= count() <= 16
    for bot, task, node in zip(bots, tasks, nodes):
        bot.stopped.set()
        await task
        node.close()


# -- admin
async def test_kill_stops_everything_and_sticks(rig, tmp_path):
    store = Store(tmp_path / "s.db")
    async with rig(store=store) as (bot, node):
        node.hear_dm("Boss", "!kill")
        await asyncio.wait_for(asyncio.shield(bot.task), 5)     # the process ends cleanly
        assert node.sent == [("@Boss", "Shut down. Restart needs `unhinged resume`.")]
    async with rig(store=store) as (bot, node):                 # restarted, still silent
        node.hear(TEST, "Dave", "unhinged?")
        await until(lambda: note(bot, "unhinged?") == "muted")
        assert node.sent == [] and bot.settings.halted


async def test_kill_sent_while_the_bot_was_offline_still_works(rig):
    async with rig(before=lambda n: n.hear_dm("Boss", "!kill")) as (bot, node):
        await asyncio.wait_for(asyncio.shield(bot.task), 5)
        assert bot.settings.halted


async def test_only_admins_can_kill(rig):
    async with rig() as (bot, node):
        node.hear_dm("Randy", "!kill")
        node.hear(TEST, "Boss", "!kill")        # channel names can be faked
        await until(lambda: note(bot, "!kill"))
        await asyncio.sleep(0.2)
        assert not bot.settings.halted and not bot.stopped.is_set()


async def test_admin_replay_is_refused(rig):
    now = int(time.time())
    async with rig() as (bot, node):
        node.hear_dm("Boss", "!unmute", timestamp=now)
        node.hear_dm("Boss", "!mute", timestamp=now + 1)
        await until(lambda: bot.settings.muted)
        node.hear_dm("Boss", "!unmute", timestamp=now - 5)
        await until(lambda: note(bot, "!unmute") == "admin: stale timestamp")
        assert bot.settings.muted


async def test_admin_changes_settings(rig):
    async with rig() as (bot, node):
        now = int(time.time())
        for n, text in enumerate(["!mode goblin", "!profanity 3", f"!chance {TEST} 40", "!chance nope 5", "!status"]):
            node.hear_dm("Boss", text, timestamp=now + n)
        await until(lambda: len(node.sent) == 5)
        assert (bot.settings.personality, bot.settings.profanity) == ("goblin", 3)
        assert bot.settings.channel(TEST).probability == 0.4 and bot.settings.channel("nope") is None


# -- AI
class FakeClaude:
    def __init__(self, text="A bespoke insult about your toaster.", stop="end_turn"):
        self.text, self.stop, self.calls = text, stop, []
        self.messages = self.beta = self
        self.beta.messages = self

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        block = type("B", (), {"type": "text", "text": self.text})
        return type("R", (), {"stop_reason": self.stop, "content": [block]})


async def test_ai_replies_and_fallbacks():
    cfg = make_config()
    cfg.ai.chance, cfg.ai.daily_limit = 1.0, 4
    bot = Bot(cfg, Store(":memory:"))
    bot.ai.client = good = FakeClaude()
    assert await bot.compose("my toaster broke", TEST) == good.text
    assert good.calls[0]["fallbacks"] == "default"
    for bad in (FakeClaude("kill yourself"), FakeClaude(stop="refusal"), FakeClaude("word " * 80)):
        bot.ai.client = bad
        reply = await bot.compose("my toaster broke", TEST)
        assert bad.calls and reply and reply not in (bad.text, good.text)
    bot.ai.client = capped = FakeClaude("Never used.")
    assert await bot.compose("again", TEST) != "Never used." and not capped.calls
