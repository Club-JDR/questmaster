"""Daily cross-check of game channel access against Discord.

The outbox guarantees that every access change committed in the database is
eventually pushed to Discord. This job is the safety net for what it cannot
see: a role removed by hand on Discord, a task an admin abandoned, a drift from
before the outbox existed. It reads Discord and **enqueues** the missing grants
through the outbox (never fixes inline), so the fix gets the usual retries and
shows up on the admin *File d'envoi Discord* page.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from core.exceptions import DiscordAPIError
from core.extensions import db
from core.repositories.discord_task import DiscordTaskRepository
from core.repositories.game import GameRepository

if TYPE_CHECKING:
    from core.models import Game
    from core.services.discord import DiscordService
    from core.services.discord_outbox import DiscordOutboxService

logger = logging.getLogger(__name__)

#: Permission overwrite type of a guild member (0 is a role).
_MEMBER_OVERWRITE = 1


@dataclass
class ReconcileReport:
    """Outcome of one reconcile run.

    Attributes:
        checked: Games compared with Discord.
        skipped: Games left alone because they still have unfinished tasks.
        granted: Access grants enqueued for players missing access.
        extra: Member overwrites on a game channel for someone neither player
            nor GM (reported, never removed: an admin may have added them).
        missing_role: Games whose role no longer exists on Discord (reported,
            nothing granted: a grant could only fail).
        errors: Games whose Discord lookup failed (retried on the next run).
        details: One line per finding, for the logs.
    """

    checked: int = 0
    skipped: int = 0
    granted: int = 0
    extra: int = 0
    missing_role: int = 0
    errors: int = 0
    details: list[str] = field(default_factory=list)


class DiscordReconcileService:
    """Compare live games' players with their Discord access and enqueue the fixes."""

    def __init__(
        self,
        discord_service: DiscordService | None = None,
        outbox: DiscordOutboxService | None = None,
        game_repository: GameRepository | None = None,
        task_repository: DiscordTaskRepository | None = None,
    ):
        from core.services.discord import DiscordService
        from core.services.discord_outbox import DiscordOutboxService

        self.discord = discord_service or DiscordService()
        self.outbox = outbox or DiscordOutboxService(discord_service=self.discord)
        self.games = game_repository or GameRepository()
        self.tasks = task_repository or DiscordTaskRepository()

    def reconcile_game_access(self) -> ReconcileReport:
        """Check every open/closed game with a channel; enqueue the missing grants.

        Games with a pending or failed outbox task are skipped: their Discord
        state is still in flight, and the outbox owns it. A game whose role was
        deleted on Discord is only reported: granting it would fail. Each game's
        grants commit on their own, so one Discord failure never loses the others.

        Returns:
            What was checked, enqueued and reported.
        """
        report = ReconcileReport()
        games = self.games.find_live_with_channel()
        try:
            roles = {str(r["id"]) for r in self.discord.list_roles()} if games else set()
        except DiscordAPIError as exc:
            report.errors += 1
            logger.warning(f"Reconcile: Discord roles lookup failed, nothing checked: {exc}")
            return report
        busy = self.tasks.game_ids_with_unfinished_tasks()
        for game in games:
            if game.id in busy:
                report.skipped += 1
            elif game.role and game.role not in roles:
                report.missing_role += 1
                report.details.append(f"game {game.id}: role {game.role} no longer on Discord")
            else:
                self._reconcile_game(game, report)
        for line in report.details:
            logger.warning(f"Reconcile: {line}")
        return report

    def _reconcile_game(self, game: Game, report: ReconcileReport) -> None:
        """Compare one game with Discord, enqueue its missing grants and commit them.

        Args:
            game: Open or closed game with a channel (and an existing role, if any).
            report: Run report, updated in place.
        """
        try:
            missing, extra = self._compare(game)
        except DiscordAPIError as exc:
            db.session.rollback()
            report.errors += 1
            logger.warning(f"Reconcile: Discord lookup failed for game {game.id}: {exc}")
            return
        report.checked += 1
        for user_id in missing:
            self.outbox.enqueue_grant_access(game, user_id)
            report.details.append(f"game {game.id}: access re-granted to {user_id}")
        for user_id in extra:
            report.details.append(f"game {game.id}: overwrite for non-player {user_id}")
        report.granted += len(missing)
        report.extra += len(extra)
        db.session.commit()

    def _compare(self, game: Game) -> tuple[list[str], list[str]]:
        """Find the players lacking access, and the member overwrites nobody explains.

        Args:
            game: Open or closed game with a channel.

        Returns:
            ``(missing, extra)`` user ids.

        Raises:
            DiscordAPIError: If a Discord read fails (other than a departed member).
        """
        player_ids = [p.id for p in game.players]
        if game.role:
            return [uid for uid in player_ids if not self._has_role(uid, game.role)], []
        channel = self.discord.get_channel(game.channel)
        members = {
            str(o["id"])
            for o in channel.get("permission_overwrites", [])
            if int(o.get("type", -1)) == _MEMBER_OVERWRITE
        }
        missing = [uid for uid in player_ids if uid not in members]
        extra = sorted(members - set(player_ids) - {game.gm_id})
        return missing, extra

    def _has_role(self, user_id: str, role_id: str) -> bool:
        """Whether a guild member holds a role; a member who left counts as fine.

        Args:
            user_id: Discord user id.
            role_id: Role to look for.

        Returns:
            True if they hold it, or are no longer on the server (nothing to grant).

        Raises:
            DiscordAPIError: If the lookup fails for another reason.
        """
        try:
            member = self.discord.get_user(user_id)
        except DiscordAPIError as exc:
            if exc.member_gone:
                return True
            raise
        return role_id in member.get("roles", [])
