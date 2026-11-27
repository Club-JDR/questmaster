"""A member's profile: what the dashboard shows of them, for the other members to see.

Interests (systems, ambiences, VTTs; the availability for the member only), the
games they play and run, their badges, kudos, statistics and network. Members
only: the API serves it behind a login.
"""

from config.constants import (
    GAME_STATUS_CLOSED,
    GAME_STATUS_OPEN,
    PROFILE_KUDOS_LATEST,
    SYSTEM_INTEREST_ROLE_GM,
    SYSTEM_INTEREST_ROLE_PLAYER,
)
from core.repositories.user import UserRepository
from core.repositories.user_system_interest import UserSystemInterestRepository
from core.repositories.vtt import VttRepository
from core.services.game import GameService
from core.services.kudos import KudosService
from core.services.player_preferences import PlayerPreferenceService
from core.services.stats import StatsService
from core.services.trophy import TrophyService
from core.utils.timezone import now_utc

#: Current games listed per role (open and closed ones).
PROFILE_GAMES_LIMIT = 24


class ProfileService:
    """Gather a member's profile from the services that own each part."""

    def __init__(self):
        self.users = UserRepository()
        self.interests = UserSystemInterestRepository()
        self.vtts = VttRepository()
        self.games = GameService()
        self.kudos = KudosService()
        self.preferences = PlayerPreferenceService()
        self.stats = StatsService()
        self.trophies = TrophyService()

    def get(self, user_id: str, viewer_id: str, period: str) -> dict:
        """A member's profile as one viewer sees it.

        Args:
            user_id: The member.
            viewer_id: Who looks (the member themselves gets their availability).
            period: Statistics period key (one of ``STATS_PERIODS``).

        Returns:
            Dict with ``user`` (the ``User``), ``former``, ``interests``,
            ``games`` (``player``/``gm`` lists of ``Game``), ``badges``,
            ``kudos`` (``count``, ``with_message``, ``latest`` ``Kudos``),
            ``stats`` (the dashboard's, network included) and ``together``
            (None for oneself, else what the viewer shares with the member).

        Raises:
            NotFoundError: If the member does not exist.
            ValidationError: If ``period`` is not a known period.
        """
        user = self.users.get_by_id_or_404(user_id)
        own = viewer_id == user_id
        latest = self.kudos.board(user_id, viewer_id, 1, PROFILE_KUDOS_LATEST).items
        return {
            "user": user,
            "former": user.not_player_as_of is not None,
            "interests": self._interests(user_id, own),
            "games": self._games(user_id, viewer_id),
            "badges": sorted(
                self.trophies.get_user_badges(user_id), key=lambda badge: badge["name"]
            ),
            "kudos": {**self.kudos.summary(user_id), "latest": latest},
            "stats": self.stats.get_member_stats(user_id, period),
            "together": None if own else self._together(viewer_id, user_id),
        }

    def _interests(self, user_id: str, own: bool) -> dict:
        """Systems by role (with their note), ambiences, VTTs; the availability if own."""
        preferences = self.preferences.get(user_id)

        def systems(role: str) -> list[dict]:
            return [
                {"id": row.system_id, "name": row.system.name, "note": row.note}
                for row in self.interests.list_by_user_and_role(user_id, role)
            ]

        wanted = set(preferences["vtt_ids"])
        return {
            "systems": {
                "player": systems(SYSTEM_INTEREST_ROLE_PLAYER),
                "gm": systems(SYSTEM_INTEREST_ROLE_GM),
            },
            "ambiences": preferences["ambiences"],
            "vtts": [
                {"id": vtt.id, "name": vtt.name} for vtt in self.vtts.get_all() if vtt.id in wanted
            ],
            "availability": preferences["availability"] if own else None,
        }

    def _games(self, user_id: str, viewer_id: str) -> dict:
        """The member's open and closed games, as a player and as the GM."""
        payload = {"user_id": viewer_id}
        statuses = [GAME_STATUS_OPEN, GAME_STATUS_CLOSED]

        def search(key: str) -> list:
            filters = {key: user_id, "status": statuses}
            return self.games.search(filters, 1, PROFILE_GAMES_LIMIT, payload).items

        return {"player": search("player_id"), "gm": search("gm_id")}

    def _together(self, viewer_id: str, user_id: str) -> dict:
        """What the viewer played with the member, and the kudos they already left them."""
        shared = self.kudos.shared_games(viewer_id, user_id)
        now = now_utc()
        return {
            "games": len(shared),
            "sessions": sum(1 for game in shared for s in game.sessions if s.start < now),
            "shared_games": shared,
            "given": self.kudos.given(viewer_id, user_id),
        }
