"""The help centre's texts: what the search reads of an article, a question's words, a guide file.

The search compares texts without accents nor case (PostgreSQL's ``french`` configuration then
stems them), so that « Événement » and « evenement » are the same word.
"""

import re
from dataclasses import dataclass, field

from core.utils.todo_detection import normalize

# Markdown marks, links' addresses and Discord's channel mentions: not words to search.
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+|<#\d+>|<@&?\d+>")
_MARKS = re.compile(r"[*_`#>|~\[\]()]")
_WORD = re.compile(r"[a-z0-9]+")
#: Lines of a guide file's header: ``key: value``, or ``- item`` under a ``key:``.
_HEADER_LINE = re.compile(r"^(?P<key>[a-z_]+):\s*(?P<value>.*)$")
_ITEM_LINE = re.compile(r"^\s+-\s+(?P<value>.+)$")
#: Header keys holding a list.
_LIST_KEYS = frozenset({"wordings", "related"})


def search_text(*texts: str) -> str:
    """What the search reads of some texts: words without accents, case nor Markdown.

    Args:
        *texts: Titles, wordings, Markdown.

    Returns:
        Their words, one space apart.
    """
    joined = " ".join(text or "" for text in texts)
    plain = _MARKS.sub(" ", _URL.sub(" ", _LINK.sub(r"\1", joined)))
    return normalize(plain)


def question_words(question: str, limit: int) -> list[str]:
    """The words of a question, as the search compares them.

    Args:
        question: What was typed.
        limit: The most words read.

    Returns:
        Its words without accents nor case, each once, in their order.
    """
    words = _WORD.findall(normalize(question))
    return list(dict.fromkeys(words))[:limit]


def parse_synonyms(text: str) -> list[list[str]]:
    """The club's synonyms, as the admins write them: one group per line, commas between.

    Args:
        text: The setting (« MJ, meneur, meneuse » on a line).

    Returns:
        The groups of two words or more, each word as the search compares it.
    """
    groups = []
    for line in (text or "").splitlines():
        words = [" ".join(_WORD.findall(normalize(word))) for word in line.split(",")]
        words = list(dict.fromkeys(word for word in words if word))
        if len(words) > 1:
            groups.append(words)
    return groups


@dataclass
class GuideFile:
    """A guide article as its file writes it.

    Attributes:
        slug: The file's name without ``.md``.
        header: Its header's values (lists for ``wordings`` and ``related``).
        body: The Markdown after the header: the detail.
    """

    slug: str
    header: dict = field(default_factory=dict)
    body: str = ""


def parse_guide_file(slug: str, text: str) -> GuideFile:
    """Read a guide file: a header between two ``---`` lines, then the detail in Markdown.

    The header holds ``key: value`` lines; ``wordings`` and ``related`` list their items on the
    lines after, each as ``  - item``.

    Args:
        slug: The file's name without ``.md``.
        text: Its content.

    Returns:
        What it holds.

    Raises:
        ValueError: If it has no header, or a line of it is not understood.
    """
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---" or "---" not in [x.strip() for x in lines[1:]]:
        raise ValueError(f"{slug}: the file must start with a header between two --- lines")
    end = 1 + [x.strip() for x in lines[1:]].index("---")
    header: dict = {}
    current = None
    for line in lines[1:end]:
        if not line.strip():
            continue
        item, pair = _ITEM_LINE.match(line), _HEADER_LINE.match(line)
        if item and current in _LIST_KEYS:
            header[current].append(item["value"].strip())
        elif pair:
            current = pair["key"]
            value = pair["value"].strip()
            header[current] = [] if current in _LIST_KEYS and not value else value
        else:
            raise ValueError(f"{slug}: header line not understood: {line!r}")
    return GuideFile(slug=slug, header=header, body="\n".join(lines[end + 1 :]).strip())
