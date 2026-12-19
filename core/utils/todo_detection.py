"""What a request's text tells: whether it holds a keyword, which game system it asks for."""

import re
import unicodedata
from collections.abc import Iterable

_URL = re.compile(r"https?://[^\s<>()\"»]+")
_QUOTED = re.compile(r"[«“\"]\s*([^«»“”\"\n]{2,100}?)\s*[»”\"]")
_EMOJI = re.compile(r"<a?:\w+:\d+>|(?<!\w):\w+:(?!\w)")
# A name: words with a capital or a digit, linking words and marks allowed between them.
_WORD = r"(?:[ldLD]')?[A-ZÀ-ÖØ-Þ0-9][\w'&+.-]*"
_LINK = r"(?:(?:de|du|des|la|le|les|of|the|a|an|and|for|in|to|et|en|à|&|:|-|–)\s+)"
_NAME = re.compile(rf"{_WORD}(?:\s+{_LINK}*{_WORD})*")
# What comes before a name, the surest first; looked for without accents nor case.
_BEFORE = (
    re.compile(
        r"\b(?:systemes?|jeux?)\b\s*(?:de\s+(?:jeu|role)\b\s*|(?:de|du)\s+)?"
        r"(?:(?:appele|nomme|suivant)\b\s*)?:?\s*"
    ),
    re.compile(r"\br?ajout(?:er|\s+de|\s+du)\b\s*:?\s*"),
)
# Where it ends: punctuation (not the dot of « V4.0 »), or the sentence going on.
_END = re.compile(
    r"[,;!?()\n]|\.(?=\s|$)"
    r"|\b(?:(?:a|dans|de|sur)\s+(?:la\s+)?)?(?:liste|qm|quest\s?master)\b"
    r"|\b(?:svp|stp|s'il|merci|please|possible|pour|dans|sur|par|avec|car|qui|que|parce|afin"
    r"|a la|au|aux|est|serait|manque|systemes?|jeux?)\b"
)
_ARTICLES = {"le", "la", "les", "un", "une", "des", "de", "du", "et", "ou", "en"}
_MAX_WORDS = 8


def _fold(text: str) -> str:
    """A composed text without accents nor case, each character at its place."""
    return "".join(
        char.lower() if len(char.lower()) == 1 else char
        for char in (unicodedata.normalize("NFD", char)[0] for char in text)
    )


def normalize(text: str) -> str:
    """A text as keywords are compared: no accent, no case, single spaces.

    Args:
        text: Any text.

    Returns:
        « Système  DE jeu » gives « systeme de jeu ».
    """
    plain = unicodedata.normalize("NFKD", text.replace("’", "'"))
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return " ".join(plain.casefold().split())


def _holds(plain: str, keyword: str) -> bool:
    """Whether a normalized text holds every part of a keyword."""
    parts = [part for part in map(normalize, keyword.split("+")) if part]
    return bool(parts) and all(re.search(rf"(?<!\w){re.escape(part)}", plain) for part in parts)


def count_keywords(text: str, keywords: Iterable[str]) -> int:
    """How many keywords a text holds, each at the start of a word.

    Args:
        text: The request.
        keywords: Words or phrases; « système » is also found in « systèmes », « ajouter + QM »
            needs both, wherever they are.

    Returns:
        The number of keywords found.
    """
    plain = normalize(text)
    return sum(_holds(plain, keyword) for keyword in keywords)


def first_url(text: str) -> str | None:
    """The first web address of a text.

    Args:
        text: The request.

    Returns:
        The address, or None.
    """
    found = _URL.search(text)
    return found[0].rstrip(".,;:!?") if found else None


def _named(rest: str) -> str | None:
    """The name a text starts with: its capitalised words, else all up to the phrase's end."""
    end = _END.search(_fold(rest))
    phrase = rest[: end.start() if end else None]
    named = _NAME.match(phrase)
    if named:
        return named[0].rstrip(" .-")
    words = phrase.split(":")[0].split()[:_MAX_WORDS]
    return None if {_fold(word) for word in words} <= _ARTICLES else " ".join(words)


def guess_system(text: str) -> str | None:
    """The game system a request names, for an admin to check.

    Args:
        text: The request.

    Returns:
        What it quotes, else what follows « système » or « jeu », else « ajouter »; None when
        nothing is there.
    """
    plain = unicodedata.normalize("NFC", text).replace("’", "'")
    plain = _EMOJI.sub(" ", _URL.sub(" ", plain))
    quoted = _QUOTED.search(plain)
    if quoted:
        return quoted[1]
    folded = _fold(plain)
    names = (_named(plain[b.end() :]) for before in _BEFORE for b in before.finditer(folded))
    return next((name for name in names if name), None)
