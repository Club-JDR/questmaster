"""Showcase service: QuestMaster data highlighted on the public site."""

import logging

from config.constants import GAME_STATUS_OPEN
from core.exceptions import DiscordAPIError
from core.extensions import cache
from core.models import Game
from core.repositories.game import GameRepository
from core.repositories.system import SystemRepository
from core.services.discord import DiscordService
from core.services.setting import SettingsService

logger = logging.getLogger(__name__)

# Bump the suffix when the figures change shape, so a deploy never reads a stale dict.
KEY_FIGURES_CACHE_KEY = "vitrine:key_figures:v3"
KEY_FIGURES_CACHE_TIMEOUT = 600  # 10 minutes
# Discord role counts move slowly and cost an API call: cached separately, longer.
ROLE_COUNTS_CACHE_KEY = "vitrine:role_counts:v1"
ROLE_COUNTS_CACHE_TIMEOUT = 24 * 3600  # 1 day
# Retry Discord sooner when the role counts could not be fetched.
ROLE_COUNTS_DEGRADED_CACHE_TIMEOUT = 60
# Discord invite from the server widget: Discord rotates it, re-read hourly; a
# few minutes only when the widget answered nothing (fallback link in use).
DISCORD_URL_CACHE_KEY = "vitrine:discord_url:v1"
DISCORD_URL_CACHE_TIMEOUT = 3600
DISCORD_URL_DEGRADED_CACHE_TIMEOUT = 300


class ShowcaseService:
    """Read-only view of QuestMaster activity for the public site home page.

    The public site reads the shared database directly (no HTTP call to
    QuestMaster); anonymous visitors never see drafts. Player and GM counts
    come from the Discord server roles.
    """

    def __init__(
        self,
        game_repository: GameRepository | None = None,
        system_repository: SystemRepository | None = None,
        discord_service: DiscordService | None = None,
        settings_service: SettingsService | None = None,
    ):
        self.games = game_repository or GameRepository()
        self.systems = system_repository or SystemRepository()
        self.discord = discord_service or DiscordService()
        self.settings = settings_service or SettingsService()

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
            ever published, whatever their status) and ``systems`` (game
            systems in the catalogue).
        """
        figures = cache.get(KEY_FIGURES_CACHE_KEY)
        if figures is None:
            figures = {
                **self._count_role_members(),
                "open_games": self.games.search({"status": [GAME_STATUS_OPEN]}, 1, 1, {}).total,
                "games_total": self.games.count_published(),
                "systems": self.systems.count(),
            }
            cache.set(KEY_FIGURES_CACHE_KEY, figures, timeout=KEY_FIGURES_CACHE_TIMEOUT)
        return figures

    def get_discord_url(self) -> str | None:
        """Return the link that brings a visitor onto the club's Discord server.

        The invite comes from the server widget (Server settings > Widget,
        with an invite channel), read from the configured server ID. When
        the widget is disabled or unreachable, falls back to the server's
        own link, which only opens for existing members. Cached for an hour,
        five minutes on the fallback so an enabled widget is picked up soon.

        Returns:
            The widget's invite URL, else ``https://discord.com/channels/<id>``,
            or ``None`` when no server ID is configured.
        """
        url = cache.get(DISCORD_URL_CACHE_KEY)
        if url is None:
            invite = self._fetch_widget_invite()
            guild_id = self.settings.get("DISCORD_GUILD_ID")
            url = invite or (f"https://discord.com/channels/{guild_id}" if guild_id else "")
            timeout = DISCORD_URL_CACHE_TIMEOUT if invite else DISCORD_URL_DEGRADED_CACHE_TIMEOUT
            cache.set(DISCORD_URL_CACHE_KEY, url, timeout=timeout)
        return url or None

    def _fetch_widget_invite(self) -> str | None:
        """Read the invite URL published by the Discord server widget.

        Returns:
            The ``instant_invite`` URL, or ``None`` when the widget is disabled,
            has no invite channel, or Discord could not be reached.
        """
        try:
            return self.discord.get_guild_widget().get("instant_invite") or None
        except (DiscordAPIError, RuntimeError) as exc:
            logger.warning("No Discord invite from the server widget: %s", exc)
            return None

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
