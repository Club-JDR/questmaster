"""The placeholders of the articles' templates, and the month's Markdown built from the games.

No member is ever named: games, events and counts alone.
"""

import re
from collections import Counter
from datetime import date

from config.constants import (
    FORMER_MEMBER_ID,
    GAME_TYPE_ONESHOT,
    POST_TEMPLATE_BLOCK_EVENTS,
    POST_TEMPLATE_BLOCK_FIGURES,
    POST_TEMPLATE_BLOCK_GAMES,
    POST_TEMPLATE_WORD_MONTH,
    POST_TEMPLATE_WORD_YEAR,
)
from config.settings import Settings
from core.models import Game, GameSession
from core.utils.dates import MOIS

_PLACEHOLDER = re.compile(r"\{([^{}\s]+)\}")
_MARKDOWN = re.compile(r"([\\`*_\[\]<>])")


def placeholders(text: str | None) -> list[str]:
    """What stands between braces in a text.

    Args:
        text: The text.

    Returns:
        The names, in order, braces left out.
    """
    return _PLACEHOLDER.findall(text or "")


def replace_placeholders(text: str | None, values: dict[str, str]) -> str | None:
    """Replace the placeholders of a text, once: what replaces them is left as it is.

    Args:
        text: The text.
        values: What stands for each name; the others stay.

    Returns:
        The text, None as given.
    """
    if text is None:
        return None
    return _PLACEHOLDER.sub(lambda found: values.get(found[1], found[0]), text)


def month_words(month: date) -> dict[str, str]:
    """The placeholders naming a month.

    Args:
        month: A day of the month.

    Returns:
        The month's name and its year.
    """
    return {
        POST_TEMPLATE_WORD_MONTH: MOIS[month.month - 1],
        POST_TEMPLATE_WORD_YEAR: str(month.year),
    }


def _plain(text: str) -> str:
    """A typed name, its Markdown signs shown as they are, on one line."""
    return _MARKDOWN.sub(r"\\\1", " ".join(text.split()))


def _count(number: int, one: str, many: str) -> str:
    return f"{number} {one if number < 2 else many}"


def _games_md(all_games: list[Game], sessions_of: Counter) -> str:
    """The month's games by name, the one-shots first, with a link to each."""
    sections = []
    for title, oneshot in (("One-shots", True), ("Campagnes", False)):
        games = [game for game in all_games if (game.type == GAME_TYPE_ONESHOT) is oneshot]
        lines = [
            f"- [{_plain(game.name)}]({Settings.QUESTMASTER_BASE_URL}/annonces/{game.slug}/) "
            f"({_plain(game.system.name)}) : {_count(sessions_of[game.id], 'session', 'sessions')}"
            for game in sorted(games, key=lambda game: (game.name.casefold(), game.id))
        ]
        if lines:
            sections.append(f"### {title}\n\n" + "\n".join(lines))
    return "\n\n".join(sections) or "Aucune partie ce mois-ci."


def _events_md(games: list[Game]) -> str:
    """The special events some of the month's games belong to."""
    counts = Counter(game.special_event for game in games if game.special_event)
    lines = [
        f"- {f'{event.emoji} ' if event.emoji else ''}{_plain(event.name)} : "
        f"{_count(count, 'partie', 'parties')}"
        for event, count in sorted(counts.items(), key=lambda item: item[0].name.casefold())
    ]
    return "\n".join(lines) or "Aucun événement ce mois-ci."


def _figures_md(games: list[Game], sessions: list[GameSession], players: int) -> str:
    """What was played, how long and by how many."""
    hours = round(sum((s.end - s.start).total_seconds() for s in sessions) / 3600)
    gms = {game.gm_id for game in games} - {FORMER_MEMBER_ID}
    systems = {game.system_id for game in games}
    return "\n".join(
        [
            f"- {_count(len(games), 'partie', 'parties')} et "
            f"{_count(len(sessions), 'session', 'sessions')}",
            f"- {_count(hours, 'heure', 'heures')} de jeu",
            f"- {_count(players, 'joueur·euse', 'joueur·euses')} et {len(gms)} MJ",
            f"- {_count(len(systems), 'système de jeu', 'systèmes de jeu')}",
        ]
    )


def month_blocks(sessions: list[GameSession], players: int) -> dict[str, str]:
    """The placeholders telling what was played in a month.

    Args:
        sessions: The month's sessions, their game loaded with its system and event.
        players: How many took part in these games.

    Returns:
        The Markdown of the games, of the events and of the figures.
    """
    sessions_of = Counter(session.game_id for session in sessions)
    games = list({session.game_id: session.game for session in sessions}.values())
    return {
        POST_TEMPLATE_BLOCK_GAMES: _games_md(games, sessions_of),
        POST_TEMPLATE_BLOCK_EVENTS: _events_md(games),
        POST_TEMPLATE_BLOCK_FIGURES: _figures_md(games, sessions, players),
    }
