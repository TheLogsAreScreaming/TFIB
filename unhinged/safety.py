"""Hard limits on what goes out, and when to shut up entirely."""

from __future__ import annotations

import re
import unicodedata

_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i"})

# This list exists so these words are never transmitted, whoever wrote the text.
_SLURS = re.compile(
    r"nigg|\bfag|faggot|\bkike|\bspics?\b|\bchinks?\b|\bgooks?\b|wetback|\bpakis?\b|\btrann(y|ies)|"
    r"\bretard|\bcoons?\b|raghead|towelhead|\bdykes?\b|\bgyppos?\b|\bbeaners?\b|\bshemales?\b")
_THREATS = re.compile(
    r"\bkys\b|\bk(ill|ys) (yo)?ur ?self|\b(go|please|should|hope you|just) die\b|"
    r"\b(i|we)('?ll| will| am going to|'?m going to|'?m gonna) (find|kill|hurt|stab|shoot|beat|come for|hunt) (you|u)\b|"
    r"\bi know where you live\b|\brape")
_PERSONAL = re.compile(r"https?://|www\.|\b[\w.+-]+@[\w-]+\.\w+|\b\+?\d[\d\s().-]{8,}\d\b", re.I)

_EMERGENCY = re.compile(
    r"\bmayday\b|\bs\.?o\.?s\.?\b|\bemergency\b|\bcall (911|999|112|000)\b|\b911\b|\binjur(y|ed|ies)\b|\bunconscious\b|"
    r"\bnot breathing\b|\bheart attack\b|\boverdos(e|ed|ing)\b|\bmissing (person|child|kid|hiker)\b|"
    r"\bsearch and rescue\b|\bevacuat|\btornado\b|\bwild ?fire\b|\bearthquake\b|\btsunami\b|\bflash flood|"
    r"\bsuicid|\bkill(ing)? my ?self\b|\bend my life\b|\bwant to die\b|\bneed (an )?ambulance\b|\bneed medical\b|"
    r"\bpassed away\b|\bfuneral\b", re.I)


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return text.lower()


def blocked(text: str) -> str | None:
    """Why this text must not be sent, or None if it is fine."""
    plain = _plain(text)
    unleet = plain.translate(_LEET)
    if _SLURS.search(plain) or _SLURS.search(unleet):
        return "slur"
    if _THREATS.search(plain) or _THREATS.search(unleet):
        return "threat"
    if _PERSONAL.search(text):
        return "link or contact details"
    return None


def is_emergency(text: str) -> bool:
    """Someone may be in real trouble: the bot leaves the channel alone."""
    return _EMERGENCY.search(_plain(text)) is not None


def ascii_only(text: str) -> str:
    """Curly quotes and dashes cost three bytes each on air."""
    for fancy, plain in {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
                         "\u2026": "...", "\u00a0": " "}.items():
        text = text.replace(fancy, plain)
    return " ".join(text.split())
