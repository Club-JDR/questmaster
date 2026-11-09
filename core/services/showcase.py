"""Showcase service: QuestMaster data highlighted on the public site."""

from config.constants import GAME_STATUS_OPEN
from core.extensions import cache
from core.models import Game
from core.repositories.game import GameRepository
from core.repositories.system import SystemRepository
from core.repositories.user import UserRepository

# Bump the suffix when the figures change shape, so a deploy never reads a stale dict.
KEY_FIGURES_CACHE_KEY = "vitrine:key_figures:v2"
KEY_FIGURES_CACHE_TIMEOUT = 600  # 10 minutes


class ShowcaseService:
    """Read-only view of QuestMaster activity for the public site home page.

    The public site reads the shared database directly (no HTTP call to
    QuestMaster); anonymous visitors never see drafts.
    """

    def __init__(
        self,
        game_repository: GameRepository | None = None,
        user_repository: UserRepository | None = None,
        system_repository: SystemRepository | None = None,
    ):
        self.games = game_repository or GameRepository()
        self.users = user_repository or UserRepository()
        self.systems = system_repository or SystemRepository()

    def list_upcoming_games(self, limit: int = 4) -> list[Game]:
        """Return the open games to advertise, soonest first.

        Uses the same search as QuestMaster's announcement list, which orders
        open games with upcoming dates first, closest first.

        Args:
            limit: Maximum number of games to return.

        Returns:
            Open games, upcoming first.
        """
        return self.games.search({"status": [GAME_STATUS_OPEN]}, 1, limit, {}).items

    def get_key_figures(self) -> dict[str, int]:
        """Return the headline figures shown on the public home page.

        Cached for ten minutes: they change slowly and are shown to every
        visitor.

        Returns:
            Dict with ``members`` (registered users), ``open_games`` (games
            currently open for registration), ``games_total`` (games ever
            published, whatever their status) and ``systems`` (game systems
            in the catalogue).
        """
        figures = cache.get(KEY_FIGURES_CACHE_KEY)
        if figures is None:
            figures = {
                "members": self.users.count(),
                "open_games": self.games.search({"status": [GAME_STATUS_OPEN]}, 1, 1, {}).total,
                "games_total": self.games.count_published(),
                "systems": self.systems.count(),
            }
            cache.set(KEY_FIGURES_CACHE_KEY, figures, timeout=KEY_FIGURES_CACHE_TIMEOUT)
        return figures
