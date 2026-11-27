"""The header's quick search: one term against games, GMs, systems, events and badges."""

from dataclasses import dataclass, field

from config.constants import (
    GAME_STATUS_ARCHIVED,
    GAME_STATUS_CLOSED,
    GAME_STATUS_DRAFT,
    GAME_STATUS_OPEN,
    QUICK_SEARCH_GAMES,
    QUICK_SEARCH_MIN_LENGTH,
    QUICK_SEARCH_OTHERS,
)
from core.models import Game, SpecialEvent, System, Trophy, User
from core.repositories.game import GameRepository
from core.repositories.special_event import SpecialEventRepository
from core.repositories.system import SystemRepository
from core.repositories.trophy import TrophyRepository
from core.repositories.user import UserRepository

#: Every status a search may list (drafts: the viewer's own only).
_STATUSES = [GAME_STATUS_OPEN, GAME_STATUS_CLOSED, GAME_STATUS_ARCHIVED, GAME_STATUS_DRAFT]


@dataclass
class QuickSearchResult:
    """What a term matches, a few of each kind (empty lists for a too short term)."""

    games: list[Game] = field(default_factory=list)
    gms: list[User] = field(default_factory=list)
    systems: list[System] = field(default_factory=list)
    events: list[SpecialEvent] = field(default_factory=list)
    trophies: list[Trophy] = field(default_factory=list)


class QuickSearchService:
    """Match a term against the names the header's search reaches."""

    def __init__(self):
        self.games = GameRepository()
        self.users = UserRepository()
        self.systems = SystemRepository()
        self.events = SpecialEventRepository()
        self.trophies = TrophyRepository()

    def search(self, term: str, viewer: User | None) -> QuickSearchResult:
        """Match a term against the games' names and the GMs, systems, events and badges.

        Args:
            term: What was typed (trimmed; shorter than ``QUICK_SEARCH_MIN_LENGTH``
                matches nothing).
            viewer: The logged-in member, or None: drafts are their own only,
                badges need ``trophy.manage`` (they have no page of their own).

        Returns:
            Up to ``QUICK_SEARCH_GAMES`` games and ``QUICK_SEARCH_OTHERS`` of the others.
        """
        term = (term or "").strip()
        if len(term) < QUICK_SEARCH_MIN_LENGTH:
            return QuickSearchResult()
        payload = {"user_id": viewer.id} if viewer else None
        games = self.games.search(
            {"name": term, "status": _STATUSES}, 1, QUICK_SEARCH_GAMES, payload
        ).items
        may_see_badges = viewer is not None and viewer.has_permission("trophy.manage")
        return QuickSearchResult(
            games=games,
            gms=self.users.find_gms_by_name(term, QUICK_SEARCH_OTHERS),
            systems=self.systems.find_matching(term, QUICK_SEARCH_OTHERS),
            events=self.events.find_matching(term, QUICK_SEARCH_OTHERS),
            trophies=(
                self.trophies.find_matching(term, QUICK_SEARCH_OTHERS) if may_see_badges else []
            ),
        )
