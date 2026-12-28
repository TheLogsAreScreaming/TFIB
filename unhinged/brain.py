"""Local reply generator: picks a bit, fills it in, never repeats itself."""

from __future__ import annotations

import random
import re
from collections import deque
from functools import lru_cache

from . import content
from .safety import ascii_only, blocked

_SLOT = re.compile(r"\{([\^=]?)(a )?(\w+)(?::([\w-]+))?\}")
_WORDS = re.compile(r"[a-z]{4,14}")
_STOP = set("""about above after again against almost also always another anyone around because been before being below between
both cannot could does doing done down during each either else even ever every everyone from further going gonna good have
having here hers himself into itself just know like little made make many maybe might more most much must myself need never
nobody nothing okay once only other others over please quite really right said same says seems should since some someone
something still such sure take than that thats their them then there these they thing things think this those though through
today tomorrow yesterday tonight later soon under until upon very want wants well went were what when where which while will with within without would
yeah your youre yours yourself didnt dont doesnt isnt cant wont ive hello hey hear unhinged""".split())


def _clean(words: list[str]) -> list[str]:
    return [" ".join(w.split()) for w in words]


def _lines(block: str) -> list[tuple[int, str]]:
    out = []
    for line in block.strip().splitlines():
        level, sep, rest = line.partition("|")
        out.append((int(level), rest) if sep and level in "0123" and len(level) == 1 else (0, line))
    return out


SLOTS = {k: _clean(v) for k, v in content.SLOTS.items()}
CATEGORIES = {k: _lines(v) for k, v in content.CATEGORIES.items()}
CONTEXT = [(re.compile(p, re.I), _lines(t)) for p, t in content.CONTEXT]
ECHO = _lines(content.ECHO)
# Posts start a conversation, so skip lines that only make sense as an answer to somebody.
SOLO = ("radio", "wisdom", "conspiracy", "invention", "motivation", "lesson", "dark", "fact")
_ANSWER = re.compile(r"^your\b|^that (idea|message)|your (logic|message|packet)|except apparently that|you typed that", re.I)
POSTS = {k: [item for item in CATEGORIES[k] if not _ANSWER.search(item[1])] for k in SOLO}
POST_KINDS = ("surprise", *SOLO, "roast", "drama")
LINES = {k: _lines(v["lines"]) for k, v in content.PERSONAS.items()}


def _choices(slot: str, profanity: int) -> list[str]:
    if slot in content.SWEARS:
        return [w for level in content.SWEARS[slot][:profanity + 1] for w in level]
    return SLOTS[slot]


def topic_word(text: str) -> str | None:
    """A lowercase word worth throwing back. Capitalised words are skipped: they may be names."""
    words = [w for w in re.findall(r"[A-Za-z']+", text) if w.islower() and "'" not in w]
    words = [w for w in words if _WORDS.fullmatch(w) and w not in _STOP and not w.endswith(("ing", "ly", "ed"))]
    return max(words, key=len) if words else None


class Brain:
    def __init__(self, spoken=(), rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.spoken = deque(spoken, maxlen=400)
        self.recent = deque(maxlen=60)      # templates used lately

    def pick_persona(self, name: str) -> str:
        return self.rng.choice(sorted(content.PERSONAS)) if name == "random" else name

    def fill(self, template: str, profanity: int, word: str | None = None) -> str:
        used: set[str] = set()
        last: dict[str, str] = {}

        def sub(m):
            mark, article, slot, arg = m.groups()
            if mark == "=":
                return last[slot]
            if slot == "n":
                low, high = arg.split("-")
                value = str(self.rng.randint(int(low), int(high)))
            elif slot == "word":
                value = word or "that"
            elif slot == "fail" and arg == "past":
                value = self.rng.choice(["composted", "laminated", "fed to a goose", "lost at sea", "set on fire"])
            else:
                options = [w for w in _choices(slot, profanity) if w not in used] or _choices(slot, profanity)
                value = self.rng.choice(options)
            used.add(value)
            last[slot] = value
            if article:
                value = ("an " if value[0] in "aeiou" else "a ") + value
            return value[0].upper() + value[1:] if mark == "^" else value

        return _SLOT.sub(sub, template)

    def _pool(self, text: str, persona: str, category: str | None, roast_ok: bool):
        """Yield template lists, in a random order that favours relevant ones."""
        if category:
            return CATEGORIES[category], None
        roll = self.rng.random()
        for pattern, lines in CONTEXT:
            if roll < 0.75 and pattern.search(text):
                return lines, None
        word = topic_word(text)
        if word and roll < 0.35 and not blocked(word):
            return ECHO, word
        if self.rng.random() < 0.4:
            return LINES[persona], None
        mix = dict(content.PERSONAS[persona]["mix"])
        if not roast_ok:
            mix.pop("roast", None)
        return CATEGORIES[self.rng.choices(list(mix), list(mix.values()))[0]], None

    def reply(self, text: str = "", persona: str = "random", profanity: int = 1, limit: int = 144,
              category: str | None = None, roast_ok: bool = True, lines: list | None = None) -> str:
        persona = self.pick_persona(persona)
        fallback = None
        for _ in range(80):
            pool, word = (lines, None) if lines else self._pool(text, persona, category, roast_ok)
            usable = [t for level, t in pool if level <= profanity]
            fresh = [t for t in usable if t not in self.recent]
            template = self.rng.choice(fresh or usable)
            out = self.fill(template, profanity, word)
            if len(out.encode()) > limit or blocked(out):
                continue
            fallback = out
            if out not in self.spoken and (template not in self.recent or not fresh):
                self.recent.append(template)
                self.remember(out)
                return out
        return fallback or "No."

    def post(self, kind: str = "surprise", persona: str = "random", profanity: int = 1, limit: int = 144) -> str:
        """A line that stands on its own, for the operator to post."""
        if kind == "surprise":
            mix = content.PERSONAS[self.pick_persona(persona)]["mix"]
            kind = self.rng.choices(SOLO, [mix.get(k, 0) + 0.5 for k in SOLO])[0]
        return self.reply("", persona, profanity, limit, lines=POSTS.get(kind) or CATEGORIES[kind])

    def remember(self, text: str):
        self.spoken.append(text)


@lru_cache
def combinations(profanity: int = 3) -> int:
    """How many different lines the local generator can produce."""
    total = 0
    groups = list(CATEGORIES.values()) + [t for _, t in CONTEXT] + [ECHO] + list(LINES.values())
    for level, template in (item for group in groups for item in group):
        if level > profanity:
            continue
        ways = 1
        for mark, _, slot, arg in _SLOT.findall(template):
            if mark == "=":
                continue
            if slot == "n":
                low, high = map(int, arg.split("-"))
                ways *= high - low + 1
            elif slot == "word":
                pass
            elif slot == "fail" and arg == "past":
                ways *= 5
            else:
                ways *= len(_choices(slot, profanity))
        total += ways
    return total


def tidy(text: str, limit: int) -> str | None:
    """Fit API output to the packet: whole sentences only, or nothing."""
    text = ascii_only(text).strip().strip('"').strip()
    if not text:
        return None
    while len(text.encode()) > limit:
        cut = max(text[:-1].rfind(". "), text[:-1].rfind("! "), text[:-1].rfind("? "))
        if cut < 20:
            return None
        text = text[:cut + 1]
    return text
