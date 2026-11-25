"""Inactivity purge: a member's data is deleted three years after their last activity.

What the privacy page promises. The club's history stays: the games they ran are
attributed to a former member, without their name, and their username leaves the
games' addresses. Their infractions stay too, under their Discord id: a member coming back
finds them again.
"""

import logging
from datetime import datetime, timedelta

from config.constants import (
    FORMER_MEMBER_ID,
    FORMER_MEMBER_NAME,
    INACTIVE_MEMBER_RETENTION,
    MEMBER_PURGE_ABNORMAL,
    MEMBER_PURGE_BATCH,
)
from core.exceptions import NotFoundError, ValidationError
from core.extensions import cache, db
from core.models.user import ProfileLookup, restore_profile_lookups, set_profile_lookup
from core.repositories.member_purge import MemberPurgeRepository
from core.repositories.setting import SettingRepository
from core.services.game import GameService
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)

#: When ``User.last_seen_at`` began to be recorded here: the first run of the purge.
RECORDED_SINCE_KEY = "member_activity_recorded_since"


class MemberPurgeService:
    """Find the members inactive for too long, and delete their data."""

    def __init__(self, repository=None, game_service=None, setting_repository=None):
        self.repo = repository or MemberPurgeRepository()
        self.games = game_service or GameService()
        self.settings = setting_repository or SettingRepository()

    def _recorded_since(self) -> datetime:
        """When activity began to be recorded, remembered on first use (commits)."""
        row = self.settings.get_by_key(RECORDED_SINCE_KEY)
        if row is not None and row.value:
            return datetime.fromisoformat(row.value)
        now = now_utc()
        self.settings.upsert(RECORDED_SINCE_KEY, now.isoformat())
        db.session.commit()
        return now

    def list_inactive(self) -> list[tuple[str, datetime]]:
        """List the members whose data is due for deletion.

        Returns:
            ``(user id, last activity)``, the longest inactive first.
        """
        since = self._recorded_since()
        return self.repo.find_inactive(now_utc() - INACTIVE_MEMBER_RETENTION, since)

    def purge(self, limit: int = MEMBER_PURGE_BATCH, *, force: bool = False) -> int:
        """Delete the data of the longest inactive members, each in their own transaction.

        Args:
            limit: Largest number of members deleted.
            force: Go on although abnormally many are due.

        Returns:
            Number of members deleted.

        Raises:
            ValidationError: Code ``TOO_MANY_INACTIVE``: more members are due than the
                club can lose in a normal period (a wrong date or a lost column).
        """
        due = self.list_inactive()
        if len(due) > MEMBER_PURGE_ABNORMAL and not force:
            raise ValidationError(
                f"{len(due)} members are due for deletion: check them first.",
                code="TOO_MANY_INACTIVE",
                details={"count": len(due)},
            )
        deleted = 0
        # The games loaded below bring their players: none is looked up on Discord.
        lookups = set_profile_lookup(ProfileLookup.OFF)
        try:
            # The limit is on deletions: members who cannot be deleted never block the rest.
            for user_id, _last in due:
                if deleted >= limit:
                    break
                try:
                    deleted += self._delete(user_id)
                except Exception:  # one member's failure never stops the others
                    db.session.rollback()
                    logger.exception(f"Member {user_id}, due for deletion, could not be deleted")
        finally:
            restore_profile_lookups(lookups)
        if deleted:
            self._clear_shared_caches()
            logger.info(f"{deleted} member(s) deleted after {INACTIVE_MEMBER_RETENTION.days} days")
        return deleted

    def _delete(self, user_id: str) -> bool:
        """Delete a member's data, unless they came back meanwhile.

        Args:
            user_id: Their id.

        Returns:
            Whether they were deleted.
        """
        before: datetime = now_utc() - INACTIVE_MEMBER_RETENTION
        if not self.repo.find_inactive(before, self._recorded_since(), user_id):
            db.session.rollback()
            return False
        self._delete_locked(user_id)
        return True

    def delete_member(self, user_id: str, *, dry_run: bool = False) -> None:
        """Delete a member's data on their request, whatever their activity.

        Args:
            user_id: Their id.
            dry_run: Only check that they can be deleted.

        Raises:
            NotFoundError: If they do not exist.
            ValidationError: Code ``MEMBER_HAS_LIVE_GAMES`` (``details.games``): the games
                they run or play must be archived, or left, first.
        """
        if user_id == FORMER_MEMBER_ID or not self.repo.lock(user_id):
            db.session.rollback()
            raise NotFoundError("User not found", resource_type="User", resource_id=user_id)
        games = self.repo.live_games(user_id)
        if games:
            db.session.rollback()
            raise ValidationError(
                f"Still in open or closed games: {', '.join(games)}.",
                code="MEMBER_HAS_LIVE_GAMES",
                details={"games": games},
            )
        if dry_run:
            db.session.rollback()
            return
        lookups = set_profile_lookup(ProfileLookup.OFF)
        try:
            self._delete_locked(user_id)
        finally:
            restore_profile_lookups(lookups)
        self._clear_shared_caches()
        logger.info("A member was deleted on request")

    def _delete_locked(self, user_id: str) -> None:
        """Delete a member whose row is locked (commits).

        Args:
            user_id: Their id.
        """
        self.repo.ensure_former_member(FORMER_MEMBER_NAME, now_utc() - timedelta(days=1))
        for game in self.repo.games_of(user_id, drafts=True):
            self.games.delete_draft(game)
        for game in self.repo.games_of(user_id, drafts=False):
            game.gm_id = FORMER_MEMBER_ID
            game.slug = self.games.generate_slug(game.name, FORMER_MEMBER_NAME, game.slug)
            db.session.flush()  # the next slug must not take this one
        self.repo.delete_member(user_id)
        db.session.commit()
        for key in ("user_profile", "user_roles", "user_perms"):
            cache.delete(f"{key}_{user_id}")

    @staticmethod
    def _clear_shared_caches() -> None:
        from core.services.special_event import SpecialEventService
        from core.services.stats import StatsService
        from core.services.trophy import TrophyService

        StatsService.invalidate_all()
        StatsService.invalidate_club()
        TrophyService.clear_leaderboard_cache()
        SpecialEventService().clear_leaderboard_cache()
