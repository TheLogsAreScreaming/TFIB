import random

import pytest

from unhinged import config, content
from unhinged.airtime import channel_text_limit, packet_len, time_on_air
from unhinged.bot import LoopGuard
from unhinged.brain import CATEGORIES, CONTEXT, ECHO, LINES, Brain, combinations, tidy, topic_word
from unhinged.config import ConfigError, Settings
from unhinged.safety import ascii_only, blocked, is_emergency
from unhinged.store import Store

EVERY_LINE = [t for g in [*CATEGORIES.values(), *(c for _, c in CONTEXT), ECHO, *LINES.values()] for t in g]


# -- config
def test_example_config_is_valid_and_safe():
    from importlib.resources import files
    cfg = config.parse(files("unhinged").joinpath("config.example.toml").read_text())
    assert cfg.bot.live is False and cfg.ai.enabled is False
    assert cfg.panel.host == "127.0.0.1"
    assert cfg.channels["#unhinged-test"].probability == 1.0


@pytest.mark.parametrize("text", [
    "[bot]\nlvie = true", "[bot]\nprobability = 1.5", "[bot]\nprobability = nan", "[bot]\nlive = 1",
    "[bot]\nadmins = ['abc']", "[bot]\npersonality = 'nice'", "[bots]\n", "not toml", "[guard]\nignore_names = ['(']",
    "[channels.Public]\nprofanity = 9", "[radio]\ntransport = 'tcp'", "[bot]\nprofanity = true", "[bot]\ndelay_max = 1",
])
def test_bad_config_is_refused(text):
    with pytest.raises(ConfigError):
        config.parse(text)


def test_runtime_changes_persist_and_reset(tmp_path):
    cfg = config.parse("[channels.Public]\nprobability = 0.1")
    first = Settings(cfg, Store(tmp_path / "s.db"))
    first.set("personality", "goblin")
    first.set_channel("Public", {"probability": 0.5})
    first.set_channel("#new", {"profanity": 0})
    again = Settings(cfg, Store(tmp_path / "s.db"))
    assert again.personality == "goblin" and again.channel("Public").probability == 0.5
    assert again.channel("#new").profanity == 0 and again.channel("#other") is None
    again.reset()
    assert again.personality == "random" and again.channel("#new") is None
    with pytest.raises(ConfigError):
        again.set("live", "yes")


# -- airtime
def test_channel_limit_counts_node_name_bytes():
    assert channel_text_limit("UNHINGED.EXE") == 146
    assert channel_text_limit("\U0001f480") == 154


def test_time_on_air_matches_reference():
    # Semtech AN1200.13 worked by hand: SF10, 250 kHz, 4/5, 16-symbol preamble, 100 bytes
    symbols = 16 + 4.25 + 8 + 20 * 5 + 5
    assert packet_len(91) == 101
    assert time_on_air(100, 10, 250, 5) == pytest.approx(symbols * 1024 / 250000, rel=0.03)
    assert time_on_air(150, 12, 125, 8) > time_on_air(150, 7, 125, 5) * 10


# -- humor
def test_thousands_of_combinations():
    assert combinations(0) > 100_000


def test_every_template_fills_and_usually_fits():
    brain = Brain(rng=random.Random(1))
    for level, line in EVERY_LINE:
        filled = [brain.fill(line, 3, "firmware") for _ in range(40)]
        assert not any("{" in f or "}" in f for f in filled), line
        assert sum(len(f.encode()) <= 144 for f in filled) >= 20, f"nearly always too long: {line}"
        assert not any(blocked(f) for f in filled), line


@pytest.mark.parametrize("persona", sorted(content.PERSONAS))
def test_replies_fit_and_do_not_repeat(persona):
    brain = Brain(rng=random.Random(2))
    out = [brain.reply("why is my node broken?", persona, 3, 120) for _ in range(150)]
    assert max(len(o.encode()) for o in out) <= 120
    assert len(set(out)) == len(out)


def test_profanity_zero_is_clean():
    dirty = [w for table in content.SWEARS.values() for level in table[1:] for w in level]
    brain = Brain(rng=random.Random(3))
    for _ in range(3000):
        line = brain.reply("my antenna broke", "random", 0)
        assert not any(w in line for w in dirty if w not in ("hot garbage",)), line


def test_context_beats_noise():
    brain = Brain(rng=random.Random(4))
    lines = [brain.reply("good morning everyone", "random", 1) for _ in range(20)]
    assert len({x for x in lines if "orning" in x or "Coffee" in x or "Prove it" in x}) >= 3


def test_topic_word_skips_names():
    assert topic_word("Margaret stole my sandwich") == "sandwich"
    assert topic_word("ok lol") is None


def test_tidy_cuts_at_sentences_only():
    assert tidy('"One whole sentence here. Two."', 200) == "One whole sentence here. Two."
    assert tidy("This is the first sentence. " + "word " * 40, 60) == "This is the first sentence."
    assert tidy("word " * 60, 60) is None


# -- safety
@pytest.mark.parametrize("text", ["go k1ll y0urself", "kys", "I will find you", "see https://x.example",
                                  "mail me a@b.com", "ring 555 123 4567 8"])
def test_blocked(text):
    assert blocked(text)


@pytest.mark.parametrize("text", ["kill the lights", "SF10 at 869.525 MHz", "ticket #4821", "a raccoon ate it",
                                  "spicy pillows", "I found a cocoon"])
def test_not_blocked(text):
    assert blocked(text) is None


def test_emergency_words():
    assert is_emergency("MAYDAY mayday") and is_emergency("he's injured, call 911") and is_emergency("S.O.S.")
    assert not is_emergency("help me choose an antenna") and not is_emergency("this sauce is great")


def test_ascii_only():
    assert ascii_only("it\u2019s \u201cfine\u201d \u2014 ok\u2026") == "it's \"fine\" - ok..."


# -- loop guard
class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def guard():
    clock = Clock()
    g = LoopGuard(config.GuardCfg(), clock)
    g.tick = lambda s: setattr(clock, "now", clock.now + s)
    return g


def test_guard_names(guard):
    for name in ("WeatherBot", "ping bot", "UNHINGED.EXE", "Hilltop Repeater"):
        assert guard.check(name, name, "c", "hi", 8)
    assert guard.check("Abbot Dave", "Abbott", "c", "hi", 8) is None


def test_guard_benches_long_exchanges_for_longer_each_time(guard):
    def talk():
        for n in range(50):
            guard.tick(10)
            if guard.check("x", "X", "c", f"message {n} at {guard.clock()}", 8):
                return n
            guard.sent("x", "c", "reply")
    assert talk() == 8
    guard.tick(1801)
    assert talk() == 8
    guard.tick(1801)
    assert guard.check("x", "X", "c", "hello", 8) == "benched"     # second bench is an hour


def test_guard_spots_inhuman_speed_repeats_and_echoes(guard):
    for n in range(3):
        guard.sent("x", "c", "short")
        guard.tick(1)
        verdict = guard.check("x", "X", "c", f"answer {n}", 100)
        guard.tick(20)
    assert "faster" in verdict
    assert [guard.check("y", "Y", "c", "beacon", 100) for _ in range(3)][-1] == "repeats the same message"
    guard.sent("z", "c", "I installed an antenna on my toaster.")
    assert "echo" in guard.check("z", "Z", "c", "RE: I installed an antenna on my toaster.", 100)


# -- store
def test_airtime_ledger_survives_restart(tmp_path):
    a = Store(tmp_path / "s.db")
    a.record_tx(5.0)
    a.close()
    assert Store(tmp_path / "s.db").tx_since(3600) == (1, 5.0)
    assert (tmp_path / "s.db").stat().st_mode & 0o077 == 0
