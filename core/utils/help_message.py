"""What Discord shows of the help centre: the FAQ channel's messages, an answer, a search.

The channel holds the contents first, then the questions by category, with each short answer;
« Réponse » shows the detail in a message only the reader sees. ``/aide`` answers the same way.
"""

import hashlib
import json

from config.constants import (
    DISCORD_BUTTON_LABEL_MAX,
    DISCORD_BUTTON_STYLE_LINK,
    DISCORD_COMPONENT_ACTION_ROW,
    DISCORD_COMPONENT_BUTTON,
    DISCORD_EMBED_LIMIT,
    DISCORD_MAX_BUTTONS_PER_ROW,
    EMBED_COLOR_BLUE,
    EMBED_COLOR_DEFAULT,
    EMBED_COLOR_GREEN,
    EMBED_COLOR_RED,
    EMBED_COLOR_YELLOW,
    HELP_SOURCE_RULES,
)
from config.settings import Settings
from core.models import HelpArticle
from core.utils.discord_channels import mention_channels
from core.utils.discord_components import action_button, button_row, clip

#: Prefix of the ``custom_id`` of « Réponse »: ``help:<article id>``.
HELP_PREFIX = "help"
#: The colour of each category, in their order (then again).
_COLORS = (EMBED_COLOR_BLUE, EMBED_COLOR_GREEN, EMBED_COLOR_YELLOW, EMBED_COLOR_RED)
#: Discord's caps: an embed's title, a message's embeds' text, its rows of buttons.
_TITLE_LENGTH = 256
_MESSAGE_TEXT = 5500
_ROWS = 5
_ANSWER_LABEL = "Réponse : "
CONTENTS_TITLE = "📖 Foire aux questions du Club JDR"
CONTENTS_TEXT = (
    "Les questions qu'on nous pose le plus, avec leur réponse courte. Le bouton **Réponse** "
    "affiche le détail, que vous seul·e voyez.\n\n"
    "Une autre question ? Tapez `/aide` suivi de votre question, ou cherchez dans l'aide de "
    "QuestMaster : {url}"
)
PLACEHOLDER_TEXT = "La foire aux questions arrive."


def help_url(slug: str | None = None) -> str:
    """The address of the help centre, or of one of its articles.

    Args:
        slug: The article, or None for the help centre.

    Returns:
        The full address on QuestMaster.
    """
    return f"{Settings.QUESTMASTER_BASE_URL}/aide/{f'{slug}/' if slug else ''}"


def article_url(article: HelpArticle) -> str:
    """Where an article is read: its page of the help centre, or its place in the rules.

    Args:
        article: The article.

    Returns:
        The full address on QuestMaster.
    """
    if article.source == HELP_SOURCE_RULES:
        return f"{Settings.QUESTMASTER_BASE_URL}{article.link_path}"
    return help_url(article.slug)


def digest(message: dict) -> str:
    """A fingerprint of what a message shows, to edit only those that changed.

    Args:
        message: Its ``content``, ``embeds`` and ``components``.

    Returns:
        A SHA-256 in hexadecimal.
    """
    return hashlib.sha256(json.dumps(message, sort_keys=True).encode()).hexdigest()


def _embed(article: HelpArticle, color: int, category: str | None) -> dict:
    embed = {
        "title": clip(article.title, _TITLE_LENGTH),
        "description": clip(mention_channels(article.summary), 4096),
        "color": color,
    }
    if category:
        embed["author"] = {"name": category}
    return embed


def _answer_button(article: HelpArticle) -> dict:
    label = clip(f"{_ANSWER_LABEL}{article.title}", DISCORD_BUTTON_LABEL_MAX)
    return action_button(f"{HELP_PREFIX}:{article.id}", label)


def _rows(buttons: list[dict]) -> list[dict]:
    step = DISCORD_MAX_BUTTONS_PER_ROW
    return [button_row(buttons[i : i + step]) for i in range(0, len(buttons), step)]


def _categories(articles: list[HelpArticle]) -> list[tuple[str, list[HelpArticle]]]:
    """The articles by category, the categories in the order of their first article."""
    groups: dict[str, list[HelpArticle]] = {}
    for article in articles:
        groups.setdefault(article.category, []).append(article)
    return list(groups.items())


def _full(message: dict, size: int, article: HelpArticle) -> bool:
    """Whether a FAQ message under way has no room left for one more article."""
    return (
        len(message["embeds"]) >= DISCORD_EMBED_LIMIT
        or message["_size"] + size > _MESSAGE_TEXT
        or len(message["_buttons"]) + bool(article.body_md) > _ROWS * DISCORD_MAX_BUTTONS_PER_ROW
    )


def faq_messages(articles: list[HelpArticle]) -> list[dict]:
    """The FAQ channel's questions: a message per category, more when one is too long.

    Args:
        articles: The published articles shown on Discord, in their order.

    Returns:
        Each message's ``content``, ``embeds`` and ``components``, with its ``label``
        (its category) for the contents.
    """
    messages = []
    for index, (category, group) in enumerate(_categories(articles)):
        color = _COLORS[index % len(_COLORS)]
        current: dict | None = None
        for article in group:
            size = len(article.title) + len(article.summary) + len(category)
            if current is None or _full(current, size, article):
                current = {"label": category, "embeds": [], "_size": 0, "_buttons": []}
                messages.append(current)
            first = not current["embeds"]
            current["embeds"].append(_embed(article, color, category if first else None))
            current["_size"] += size
            if article.body_md:
                current["_buttons"].append(_answer_button(article))
    return [
        {
            "label": m["label"],
            "content": "",
            "embeds": m["embeds"],
            "components": _rows(m.pop("_buttons")),
        }
        for m in messages
    ]


def contents_message(links: list[tuple[str, str]]) -> dict:
    """The channel's first message: what it holds, and a link to each category.

    Args:
        links: Each category's label and its message's address, in order.

    Returns:
        Its ``content``, ``embeds`` and ``components``.
    """
    buttons, seen = [], set()
    for label, url in links:
        if label in seen:  # a category in several messages: its first one
            continue
        seen.add(label)
        buttons.append(
            {
                "type": DISCORD_COMPONENT_BUTTON,
                "style": DISCORD_BUTTON_STYLE_LINK,
                "label": clip(label, DISCORD_BUTTON_LABEL_MAX),
                "url": url,
            }
        )
    buttons.append(
        {
            "type": DISCORD_COMPONENT_BUTTON,
            "style": DISCORD_BUTTON_STYLE_LINK,
            "label": "Toute l'aide sur QuestMaster",
            "url": help_url(),
        }
    )
    step = DISCORD_MAX_BUTTONS_PER_ROW
    rows = [
        {"type": DISCORD_COMPONENT_ACTION_ROW, "components": buttons[i : i + step]}
        for i in range(0, min(len(buttons), _ROWS * step), step)
    ]
    embed = {
        "title": CONTENTS_TITLE,
        "description": CONTENTS_TEXT.format(url=help_url()),
        "color": EMBED_COLOR_DEFAULT,
    }
    return {"content": "", "embeds": [embed], "components": rows}


def message_url(guild_id: str | None, channel_id: str, message_id: str) -> str:
    """The address of a message, to link to it.

    Args:
        guild_id: The server.
        channel_id: The channel.
        message_id: The message.

    Returns:
        Its Discord address.
    """
    return f"https://discord.com/channels/{guild_id or '@me'}/{channel_id}/{message_id}"


def answer_embed(article: HelpArticle) -> dict:
    """An article whole: its short answer, then its detail, with its address.

    Args:
        article: The article.

    Returns:
        The embed (its text fits: the detail takes 4,000 characters at most).
    """
    if article.source == HELP_SOURCE_RULES:  # the full text alone, which prevails
        parts = [article.body_md, f"[Lire dans le règlement]({article_url(article)})"]
    else:
        parts = [article.summary, article.body_md]
    if article.link_path and article.source != HELP_SOURCE_RULES:
        parts.append(
            f"[Le faire sur QuestMaster]({Settings.QUESTMASTER_BASE_URL}{article.link_path})"
        )
    text = mention_channels("\n\n".join(part for part in parts if part))
    return {
        "title": clip(article.title, _TITLE_LENGTH),
        "url": article_url(article),
        "description": clip(text, 4096),
        "color": EMBED_COLOR_DEFAULT,
    }


def search_answer(question: str, articles: list[HelpArticle]) -> dict:
    """What ``/aide <question>`` answers: the best article whole, then a few others.

    Args:
        question: What was asked.
        articles: The articles found, best first (at least one).

    Returns:
        The message's ``content`` and ``embeds``.
    """
    best, others = articles[0], articles[1:]
    embeds = [answer_embed(best)]
    if others:
        lines = [f"- [{clip(a.title, 150)}]({article_url(a)})" for a in others]
        embeds.append(
            {
                "title": "Voir aussi",
                "description": "\n".join(lines),
                "color": EMBED_COLOR_DEFAULT,
            }
        )
    return {"content": f"« {clip(question, 200)} »", "embeds": embeds}
