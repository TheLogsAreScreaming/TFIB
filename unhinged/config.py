"""Config file loading, validation, and saved runtime overrides."""

from __future__ import annotations

import dataclasses
import os
import re
import tomllib
import typing
from dataclasses import dataclass, field
from pathlib import Path

PERSONALITIES = (
    "menace", "village_idiot", "philosopher", "drunk_engineer", "technician",
    "corporate", "einstein", "goblin", "chaos", "random",
)


class ConfigError(ValueError):
    pass


@dataclass
class RadioCfg:
    transport: str = "serial"
    port: str = "auto"
    baud: int = 115200
    host: str = ""
    tcp_port: int = 5000


@dataclass
class BotCfg:
    live: bool = False
    personality: str = "random"
    profanity: int = 1
    max_bytes: int = 144
    probability: float = 0.05
    delay_min: float = 4.0
    delay_max: float = 20.0
    reply_to_dms: bool = True
    always_answer_mentions: bool = True
    triggers: list = field(default_factory=lambda: ["unhinged"])
    admins: list = field(default_factory=list)


@dataclass
class LimitsCfg:
    max_airtime_percent: float = 1.0
    max_per_minute: int = 4
    min_gap: float = 8.0
    user_cooldown: float = 60.0
    busy_percent: float = 25.0


@dataclass
class GuardCfg:
    ignore_names: list = field(default_factory=lambda: [
        r"\bbot\b", r"bot$", r"\.exe$", r"^bbs\b", "repeater", "gateway"])
    max_exchanges: int = 8
    window: float = 600.0
    bench: float = 1800.0
    emergency_quiet: float = 1800.0


@dataclass
class ChannelCfg:
    enabled: bool = True
    probability: float | None = None
    profanity: int | None = None
    personality: str | None = None
    cooldown: float | None = None
    max_exchanges: int | None = None


@dataclass
class AiCfg:
    enabled: bool = False
    model: str = "claude-opus-5-6"
    chance: float = 0.5
    daily_limit: int = 200


@dataclass
class PanelCfg:
    enabled: bool = True
    host: str = "127.0.0.1"
    port: int = 8737


@dataclass
class LogCfg:
    level: str = "INFO"


@dataclass
class Config:
    radio: RadioCfg = field(default_factory=RadioCfg)
    bot: BotCfg = field(default_factory=BotCfg)
    limits: LimitsCfg = field(default_factory=LimitsCfg)
    guard: GuardCfg = field(default_factory=GuardCfg)
    ai: AiCfg = field(default_factory=AiCfg)
    panel: PanelCfg = field(default_factory=PanelCfg)
    log: LogCfg = field(default_factory=LogCfg)
    channels: dict[str, ChannelCfg] = field(default_factory=dict)


def _build(cls, data, where):
    if not isinstance(data, dict):
        raise ConfigError(f"[{where}] must be a table")
    hints = typing.get_type_hints(cls)
    out = {}
    for key, value in data.items():
        if key not in hints:
            raise ConfigError(f"[{where}] unknown setting '{key}'")
        types = typing.get_args(hints[key]) or (hints[key],)
        if float in types and type(value) is int:
            value = float(value)
        # exact type: bool is a subclass of int and must not pass for one
        if type(value) not in types:
            want = "/".join(t.__name__ for t in types if t is not type(None))
            raise ConfigError(f"[{where}] '{key}' must be {want}, got {value!r}")
        out[key] = value
    return cls(**out)


def _range(name, value, low, high):
    # written so that NaN fails too
    if value is not None and not low <= value <= high:
        raise ConfigError(f"{name} must be between {low} and {high}, got {value}")


def check_channel(name: str, ch: ChannelCfg) -> None:
    where = f"channels.{name}"
    _range(f"{where}.probability", ch.probability, 0, 1)
    _range(f"{where}.profanity", ch.profanity, 0, 3)
    _range(f"{where}.cooldown", ch.cooldown, 0, 86400)
    _range(f"{where}.max_exchanges", ch.max_exchanges, 1, 1000)
    if ch.personality is not None and ch.personality not in PERSONALITIES:
        raise ConfigError(f"{where}.personality '{ch.personality}' is not one of {', '.join(PERSONALITIES)}")


def validate(cfg: Config) -> Config:
    b, l, g = cfg.bot, cfg.limits, cfg.guard
    if cfg.radio.transport not in ("serial", "tcp"):
        raise ConfigError("radio.transport must be 'serial' or 'tcp'")
    if cfg.radio.transport == "tcp" and not cfg.radio.host:
        raise ConfigError("radio.host is required when transport is 'tcp'")
    if b.personality not in PERSONALITIES:
        raise ConfigError(f"bot.personality '{b.personality}' is not one of {', '.join(PERSONALITIES)}")
    _range("bot.profanity", b.profanity, 0, 3)
    _range("bot.max_bytes", b.max_bytes, 40, 160)
    _range("bot.probability", b.probability, 0, 1)
    _range("bot.delay_min", b.delay_min, 0, 600)
    _range("bot.delay_max", b.delay_max, b.delay_min, 600)
    _range("limits.max_airtime_percent", l.max_airtime_percent, 0.01, 10)
    _range("limits.max_per_minute", l.max_per_minute, 1, 60)
    _range("limits.min_gap", l.min_gap, 0, 3600)
    _range("limits.user_cooldown", l.user_cooldown, 0, 86400)
    _range("limits.busy_percent", l.busy_percent, 0, 100)
    _range("guard.max_exchanges", g.max_exchanges, 1, 1000)
    _range("guard.window", g.window, 1, 86400)
    _range("guard.bench", g.bench, 1, 86400)
    _range("guard.emergency_quiet", g.emergency_quiet, 0, 86400)
    _range("ai.chance", cfg.ai.chance, 0, 1)
    _range("ai.daily_limit", cfg.ai.daily_limit, 0, 1_000_000)
    _range("panel.port", cfg.panel.port, 0, 65535)
    for key in b.admins:
        if not isinstance(key, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", key):
            raise ConfigError("bot.admins entries must be full 64-character hex public keys")
    b.admins = [k.lower() for k in b.admins]
    for word in b.triggers:
        if not isinstance(word, str) or not word.strip():
            raise ConfigError("bot.triggers entries must be non-empty text")
    for pattern in g.ignore_names:
        try:
            re.compile(pattern)
        except (re.error, TypeError) as exc:
            raise ConfigError(f"guard.ignore_names: bad pattern {pattern!r}: {exc}") from None
    if cfg.log.level.upper() not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        raise ConfigError("log.level must be DEBUG, INFO, WARNING or ERROR")
    for name, ch in cfg.channels.items():
        check_channel(name, ch)
    return cfg


def parse(text: str) -> Config:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"not valid TOML: {exc}") from None
    sections = {f.name: f for f in dataclasses.fields(Config)}
    hints = typing.get_type_hints(Config)
    parts = {}
    for name, data in raw.items():
        if name not in sections:
            raise ConfigError(f"unknown section [{name}]")
        if name == "channels":
            if not isinstance(data, dict):
                raise ConfigError("[channels] must be a table")
            parts[name] = {n: _build(ChannelCfg, c, f"channels.{n}") for n, c in data.items()}
        else:
            parts[name] = _build(hints[name], data, name)
    return validate(Config(**parts))


def home() -> Path:
    return Path(os.environ.get("UNHINGED_HOME") or Path.home() / ".local/share/unhinged")


def load(path: Path) -> Config:
    try:
        return parse(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"no config at {path} - run `unhinged init` first") from None


class Settings:
    """The config file with saved runtime changes laid over it."""

    KEYS = ("live", "personality", "profanity", "muted")

    def __init__(self, cfg: Config, store):
        self.cfg, self.store = cfg, store

    def _get(self, key, default):
        return self.store.get(f"set:{key}", default)

    @property
    def live(self) -> bool:
        return self._get("live", self.cfg.bot.live)

    @property
    def muted(self) -> bool:
        return self._get("muted", False)

    @property
    def halted(self) -> bool:
        return self.store.get("halted", False)

    @property
    def personality(self) -> str:
        return self._get("personality", self.cfg.bot.personality)

    @property
    def profanity(self) -> int:
        return self._get("profanity", self.cfg.bot.profanity)

    def set(self, key: str, value) -> None:
        if key in ("live", "muted"):
            ok = type(value) is bool
        elif key == "personality":
            ok = value in PERSONALITIES
        elif key == "profanity":
            ok = type(value) is int and 0 <= value <= 3
        else:
            raise ConfigError(f"unknown setting '{key}'")
        if not ok:
            raise ConfigError(f"bad value for {key}: {value!r}")
        self.store.set(f"set:{key}", value)

    def channels(self) -> dict[str, ChannelCfg]:
        merged = {n: dataclasses.replace(c) for n, c in self.cfg.channels.items()}
        for name, saved in self._get("channels", {}).items():
            merged[name] = dataclasses.replace(merged.get(name, ChannelCfg()), **saved)
        return merged

    def channel(self, name: str) -> ChannelCfg | None:
        """Effective settings for an allowlisted, enabled channel; None if not allowed."""
        ch = self.channels().get(name)
        if ch is None or not ch.enabled:
            return None
        return ChannelCfg(
            enabled=True,
            probability=self.cfg.bot.probability if ch.probability is None else ch.probability,
            profanity=self.profanity if ch.profanity is None else ch.profanity,
            personality=ch.personality or self.personality,
            cooldown=self.cfg.limits.user_cooldown if ch.cooldown is None else ch.cooldown,
            max_exchanges=self.cfg.guard.max_exchanges if ch.max_exchanges is None else ch.max_exchanges,
        )

    def set_channel(self, name: str, changes: dict) -> None:
        built = _build(ChannelCfg, changes, f"channels.{name}")
        check_channel(name, built)
        saved = self._get("channels", {})
        saved.setdefault(name, {}).update({k: getattr(built, k) for k in changes})
        self.store.set("set:channels", saved)

    def reset(self) -> None:
        self.store.delete_prefix("set:")
