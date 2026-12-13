"""Showcase service: QuestMaster data highlighted on the public site."""

import logging
import secrets

from config.constants import GAME_STATUS_OPEN
from core.exceptions import DiscordAPIError
from core.extensions import cache
from core.models import Game, GameSession
from core.repositories.game import GameRepository
from core.repositories.game_session import GameSessionRepository
from core.repositories.membership import MembershipRepository
from core.repositories.special_event import SpecialEventRepository
from core.repositories.system import SystemRepository
from core.services.discord import DiscordService
from core.services.setting import DISCORD_INVITE_KEY, SettingsService
from core.utils.discord_invite import invite_url, parse_invite_code
from core.utils.timezone import now_utc, to_local

logger = logging.getLogger(__name__)

# Bump the suffix when the figures change shape, so a deploy never reads a stale dict.
KEY_FIGURES_CACHE_KEY = "vitrine:key_figures:v4"
KEY_FIGURES_CACHE_TIMEOUT = 600  # 10 minutes
# Discord role counts move slowly and cost an API call: cached separately, longer.
ROLE_COUNTS_CACHE_KEY = "vitrine:role_counts:v1"
ROLE_COUNTS_CACHE_TIMEOUT = 24 * 3600  # 1 day
# Retry Discord sooner when the role counts could not be fetched.
ROLE_COUNTS_DEGRADED_CACHE_TIMEOUT = 60
# The events running, with their open games: short, an event is switched on by hand.
RUNNING_EVENTS_CACHE_KEY = "vitrine:running_events:v1"
RUNNING_EVENTS_CACHE_TIMEOUT = 300  # 5 minutes
# The version of the site's cached pages: the site reads it every few seconds and
# empties its page cache when it changes. Never expires; a flushed cache makes a new one.
SITE_PAGES_VERSION_KEY = "vitrine:pages_version"


class ShowcaseService:
    """Read-only view of QuestMaster activity for the public site home page.

    Served to the public site by ``/api/v1/public/home/``; anonymous visitors
    never see drafts. Player and GM counts come from the Discord server roles.
    """

    def __init__(
        self,
        game_repository: GameRepository | None = None,
        system_repository: SystemRepository | None = None,
        discord_service: DiscordService | None = None,
        settings_service: SettingsService | None = None,
        event_repository: SpecialEventRepository | None = None,
    ):
        self.games = game_repository or GameRepository()
        self.systems = system_repository or SystemRepository()
        self.memberships = MembershipRepository()
        self.discord = discord_service or DiscordService()
        self.settings = settings_service or SettingsService()
        self.events = event_repository or SpecialEventRepository()
        self.sessions = GameSessionRepository()

    @staticmethod
    def get_pages_version() -> str:
        """Return the version of the public site's cached pages.

        The site reads it every few seconds (``/api/v1/public/cache-version/``) and
        empties its page cache when it changes. A flushed cache starts a new version:
        the first worker to add one wins, so two workers never give two versions.

        Returns:
            An opaque token.
        """
        version = cache.get(SITE_PAGES_VERSION_KEY)
        if version is None:
            mine = secrets.token_hex(8)
            cache.add(SITE_PAGES_VERSION_KEY, mine, timeout=0)
            # Another worker's token if it added first; ours if Redis is out of reach.
            version = cache.get(SITE_PAGES_VERSION_KEY) or mine
        return version

    @staticmethod
    def purge_site_pages() -> None:
        """Have the public site drop its cached pages, within a few seconds."""
        cache.set(SITE_PAGES_VERSION_KEY, secrets.token_hex(8), timeout=0)

    @classmethod
    def clear_cache(cls) -> None:
        """Drop the home page's cached data (figures, Discord counts, events) and the site's pages."""
        cache.delete_many(KEY_FIGURES_CACHE_KEY, ROLE_COUNTS_CACHE_KEY, RUNNING_EVENTS_CACHE_KEY)
        cls.purge_site_pages()

    def list_upcoming_games(self, limit: int = 5) -> list[Game]:
        """Return the open games with a seat left to advertise, soonest first.

        Uses the same search as QuestMaster's announcement list, which orders
        open games with upcoming dates first, closest first. A full game the GM
        has not closed yet is left out (nobody can join it), unless it picks
        its players: applications stay open past the party size.

        Args:
            limit: Maximum number of games to return.

        Returns:
            Open games with a seat left or picking their players, upcoming first.
        """
        filters = {"status": [GAME_STATUS_OPEN], "has_seats": True}
        return self.games.search(filters, 1, limit, {}).items

    def list_upcoming_sessions(self, limit: int = 5) -> list[GameSession]:
        """Return the next sessions to advertise, one per game, soonest first.

        Open and closed games alike: the home page shows what is being played,
        not only what can still be joined.

        Args:
            limit: Maximum number of sessions to return.

        Returns:
            Each published game's next session, their game loaded.
        """
        return self.sessions.find_next_per_game(now_utc(), limit)

    def get_key_figures(self) -> dict[str, int | None]:
        """Return the headline figures shown on the public home page.

        Cached for ten minutes: they change slowly and are shown to every
        visitor. The Discord role counts are cached for a day on their own
        (a minute only when Discord is unreachable, the counts then being
        ``None``).

        Returns:
            Dict with ``players`` and ``gms`` (Discord server members holding
            the player / GM role, or ``None`` if unavailable), ``open_games``
            (games currently open for registration), ``games_total`` (games
            ever published, whatever their status), ``systems`` (game
            systems in the catalogue) and ``members`` (the current season's
            active memberships; activating one clears the cache).
        """
        figures = cache.get(KEY_FIGURES_CACHE_KEY)
        if figures is None:
            figures = {
                **self._count_role_members(),
                "open_games": self.games.search({"status": [GAME_STATUS_OPEN]}, 1, 1, {}).total,
                "games_total": self.games.count_published(),
                "systems": self.systems.count(),
                "members": self.memberships.count_active(to_local(now_utc()).year),
            }
            cache.set(KEY_FIGURES_CACHE_KEY, figures, timeout=KEY_FIGURES_CACHE_TIMEOUT)
        return figures

    def list_running_events(self) -> list[dict]:
        """Return the special events running now, with their open games (cached).

        Cached for five minutes: shown to every visitor, switched on and off by hand.

        Returns:
            ``{"id", "name", "emoji", "color", "open_games"}`` dicts, by name;
            ``color`` is ``#rrggbb`` or None.
        """
        events = cache.get(RUNNING_EVENTS_CACHE_KEY)
        if events is None:
            events = [
                {
                    "id": event.id,
                    "name": event.name,
                    "emoji": event.emoji or None,
                    "color": f"#{event.color:06x}" if isinstance(event.color, int) else None,
                    "open_games": self.games.search(
                        {"status": [GAME_STATUS_OPEN], "special_event_ids": [event.id]}, 1, 1, {}
                    ).total,
                }
                for event in self.events.get_active()
            ]
            cache.set(RUNNING_EVENTS_CACHE_KEY, events, timeout=RUNNING_EVENTS_CACHE_TIMEOUT)
        return events

    def get_discord_url(self) -> str | None:
        """Return the link that brings a visitor onto the club's Discord server.

        The invite is the ``DISCORD_INVITE`` setting: the admin's override, else
        the environment's, else the club's permanent invite.

        Returns:
            The invite link, or ``None`` when the configured invite is invalid.
        """
        code = parse_invite_code(self.settings.get(DISCORD_INVITE_KEY))
        if code is None:
            logger.warning("The configured Discord invite is neither a code nor a link")
            return None
        return invite_url(code)

    def _count_role_members(self) -> dict[str, int | None]:
        """Count the Discord server members holding the player and GM roles.

        Cached for a day, or a minute when Discord could not be reached.

        Returns:
            Dict with ``players`` and ``gms``, each ``None`` when the role is
            not configured or Discord could not be reached.
        """
        counts = cache.get(ROLE_COUNTS_CACHE_KEY)
        if counts is None:
            counts = self._fetch_role_counts()
            degraded = counts["players"] is None or counts["gms"] is None
            timeout = ROLE_COUNTS_DEGRADED_CACHE_TIMEOUT if degraded else ROLE_COUNTS_CACHE_TIMEOUT
            cache.set(ROLE_COUNTS_CACHE_KEY, counts, timeout=timeout)
        return counts

    def _fetch_role_counts(self) -> dict[str, int | None]:
        """Ask Discord how many members hold the player and GM roles.

        Returns:
            Dict with ``players`` and ``gms``, each ``None`` when the role is
            not configured or Discord could not be reached.
        """
        player_role = self.settings.get("DISCORD_PLAYER_ROLE_ID")
        gm_role = self.settings.get("DISCORD_GM_ROLE_ID")
        try:
            counts = self.discord.get_role_member_counts()
        except DiscordAPIError, RuntimeError:
            logger.warning("Could not fetch Discord role member counts", exc_info=True)
            return {"players": None, "gms": None}
        return {
            "players": counts.get(player_role, 0) if player_role else None,
            "gms": counts.get(gm_role, 0) if gm_role else None,
        }
