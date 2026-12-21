"""What Discord shows of the club's rules: the channel's messages, and an article in full.

Each published document takes one message or more: its title and version first, then each
article's short version (or its full text when it has none). « Détail » shows the full text in
a message only the reader sees.
"""

from config.constants import (
    DISCORD_BUTTON_LABEL_MAX,
    DISCORD_EMBED_LIMIT,
    DISCORD_MAX_BUTTONS_PER_ROW,
    EMBED_COLOR_BLUE,
    EMBED_COLOR_DEFAULT,
    RULES_GM,
    RULES_NAMES,
    RULES_NUMBERING,
    RULES_PATHS,
)
from config.settings import Settings
from core.models import RuleVersion
from core.utils.discord_channels import mention_channels
from core.utils.discord_components import action_button, button_row, clip
from core.utils.timezone import format_local

#: Prefix of the ``custom_id`` of « Détail »: ``rules:<article id>``.
RULES_PREFIX = "rules"
_COLORS = {RULES_GM: EMBED_COLOR_BLUE}
#: Discord's caps: an embed's title and text, a message's embeds' text, its rows of buttons.
_TITLE_LENGTH = 256
_TEXT_LENGTH = 4096
_MESSAGE_TEXT = 5500
_ROWS = 5


def rules_anchor(document: str, number: int) -> str:
    """An article's place on its public page, by its number: as its label reads, not its id.

    Args:
        document: Which rules.
        number: Its rank in the version in force.

    Returns:
        ``article-3``, or ``article-mj-3`` for the GMs'.
    """
    return f"article-{'mj-' if document == RULES_GM else ''}{number}"


def rules_path(document: str, number: int | None = None) -> str:
    """The public page of a document, or of one of its articles, on QuestMaster.

    Args:
        document: Which rules.
        number: An article's rank, for its anchor.

    Returns:
        The path, with the article's anchor.
    """
    anchor = f"#{rules_anchor(document, number)}" if number else ""
    return f"{RULES_PATHS[document]}{anchor}"


def rules_url(document: str, number: int | None = None) -> str:
    """The full address of a document's public page, or of one of its articles.

    Args:
        document: Which rules.
        number: An article's rank, for its anchor.

    Returns:
        The full address on QuestMaster.
    """
    return f"{Settings.QUESTMASTER_BASE_URL}{rules_path(document, number)}"


def article_label(document: str, number: int) -> str:
    """An article's name by its number: « Article 3 », « Article MJ3 ».

    Args:
        document: Which rules.
        number: Its rank, from 1.

    Returns:
        The label.
    """
    return f"{RULES_NUMBERING[document]}{number}"


def article_heading(document: str, number: int, article: dict) -> str:
    """An article's heading: its emoji, its number and its title.

    Args:
        document: Which rules.
        number: Its rank, from 1.
        article: Its snapshot.

    Returns:
        « 🚪 Article 1 – Arrivée et présentation ».
    """
    emoji = f"{article['emoji']} " if article.get("emoji") else ""
    return f"{emoji}{article_label(document, number)} – {article['title']}"


def _header(version: RuleVersion) -> dict:
    day = format_local(version.published_at, "%d/%m/%Y")
    text = (
        f"Version {version.number}, en vigueur depuis le {day}. Les boutons **Détail** affichent "
        f"le texte complet, qui fait foi, et que vous seul·e voyez. Tout le règlement : "
        f"{rules_url(version.document)}"
    )
    return {
        "title": clip(RULES_NAMES[version.document], _TITLE_LENGTH),
        "description": text,
        "color": _COLORS.get(version.document, EMBED_COLOR_DEFAULT),
    }


def _article_embed(version: RuleVersion, number: int, article: dict) -> dict:
    text = mention_channels(article["summary"] or article["body_md"])
    return {
        "title": clip(article_heading(version.document, number, article), _TITLE_LENGTH),
        "description": clip(text, _TEXT_LENGTH),
        "color": _COLORS.get(version.document, EMBED_COLOR_DEFAULT),
    }


def _detail_button(version: RuleVersion, number: int, article: dict) -> dict:
    label = clip(f"Détail : {article_label(version.document, number)}", DISCORD_BUTTON_LABEL_MAX)
    return action_button(f"{RULES_PREFIX}:{article['id']}", label)


def _size(embed: dict) -> int:
    return len(embed["title"]) + len(embed["description"])


def rules_messages(version: RuleVersion) -> list[dict]:
    """A published document's messages in the channel, as few as Discord allows.

    Args:
        version: The version in force.

    Returns:
        Each message's ``content``, ``embeds`` and ``components``.
    """
    header = _header(version)
    messages = [{"embeds": [header], "_size": _size(header), "_buttons": []}]
    for number, article in enumerate(version.articles, start=1):
        embed = _article_embed(version, number, article)
        current = messages[-1]
        detail = bool(article["summary"])
        if (
            len(current["embeds"]) >= DISCORD_EMBED_LIMIT
            or current["_size"] + _size(embed) > _MESSAGE_TEXT
            or len(current["_buttons"]) + detail > _ROWS * DISCORD_MAX_BUTTONS_PER_ROW
        ):
            current = {"embeds": [], "_size": 0, "_buttons": []}
            messages.append(current)
        current["embeds"].append(embed)
        current["_size"] += _size(embed)
        if detail:
            current["_buttons"].append(_detail_button(version, number, article))
    step = DISCORD_MAX_BUTTONS_PER_ROW
    return [
        {
            "content": "",
            "embeds": m["embeds"],
            "components": [
                button_row(m["_buttons"][i : i + step]) for i in range(0, len(m["_buttons"]), step)
            ],
        }
        for m in messages
    ]


def detail_embed(document: str, number: int, article: dict) -> dict:
    """An article in full, as « Détail » shows it.

    Args:
        document: Which rules.
        number: Its rank in the version in force.
        article: Its snapshot.

    Returns:
        The embed, linked to the article on the public page.
    """
    return {
        "title": clip(article_heading(document, number, article), _TITLE_LENGTH),
        "url": rules_url(document, number),
        "description": clip(mention_channels(article["body_md"]), _TEXT_LENGTH),
        "color": _COLORS.get(document, EMBED_COLOR_DEFAULT),
    }
