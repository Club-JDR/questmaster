"""GameSession service for play session management."""

from __future__ import annotations

import calendar
import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from config.constants import (
    GAME_STATUS_DRAFT,
    HUMAN_TIMEFORMAT,
    MAX_SESSION_DURATION_HOURS,
    SESSION_REMINDER_HORIZON_HOURS,
)
from core.exceptions import SessionConflictError, ValidationError
from core.extensions import cache, db
from core.models import GameSession
from core.repositories.game_session import GameSessionRepository
from core.utils.scheduling import intervals_overlap
from core.utils.timezone import APP_TIMEZONE, format_local, now_utc, to_utc

if TYPE_CHECKING:
    from core.models import Game

logger = logging.getLogger(__name__)


class GameSessionService:
    """Service layer for GameSession operations.

    Handles session creation, deletion, updates, and conflict detection.
    With ``notify=True``, the session embed posted in the game channel is
    enqueued in the Discord outbox, in the same transaction as the change.
    """

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}>"

    def __init__(self, repository=None, outbox=None):
        from core.services.discord_outbox import DiscordOutboxService

        self.repo = repository or GameSessionRepository()
        self.outbox = outbox or DiscordOutboxService()

    def create(
        self, game: Game, start: datetime, end: datetime, *, notify: bool = False
    ) -> GameSession:
        """Create a new game session.

        Args:
            game: Game instance to add the session to.
            start: Session start datetime.
            end: Session end datetime.
            notify: Announce the session in the game channel (``add-session`` embed).

        Returns:
            Created GameSession instance.

        Raises:
            ValidationError: If start >= end.
            SessionConflictError: If the session overlaps with an existing one.
        """
        self._validate_times(start, end)

        if self._has_conflict(game, start, end):
            raise SessionConflictError(
                "Session overlaps with an existing session.", game_id=game.id
            )

        session = GameSession(
            start=start, end=end, reminder_sent=self._within_reminder_horizon(start)
        )
        self.repo.add(session)
        game.sessions.append(session)
        if notify:
            self.outbox.enqueue_game_embed(
                game, "add-session", start=_human(start), end=_human(end)
            )
        db.session.commit()
        logger.info(f"Session added for game {game.id} from {start} to {end}")
        self._invalidate_stats(game)
        return session

    def delete(self, session: GameSession, *, notify: bool = False) -> None:
        """Delete a game session.

        Args:
            session: GameSession instance to delete.
            notify: Announce the cancellation in the game channel (``del-session`` embed).
        """
        game = session.game
        game_id = session.game_id
        start = session.start
        end = session.end
        self.repo.delete(session)
        if notify:
            self.outbox.enqueue_game_embed(
                game, "del-session", start=_human(start), end=_human(end)
            )
        db.session.commit()
        logger.info(f"Session removed for game {game_id} from {start} to {end}")
        self._invalidate_stats(game)

    def update(
        self,
        session: GameSession,
        new_start: datetime,
        new_end: datetime,
        *,
        notify: bool = False,
    ) -> GameSession:
        """Update a session's start/end times.

        Recomputes ``reminder_sent``: the prior reminder decision no longer
        applies to the new time (see ``_within_reminder_horizon``).

        Args:
            session: Existing GameSession instance.
            new_start: New start datetime.
            new_end: New end datetime.
            notify: Announce the new times in the game channel (``edit-session`` embed).

        Returns:
            Updated GameSession instance.

        Raises:
            ValidationError: If new_start >= new_end.
            SessionConflictError: If new times overlap another session.
        """
        self._validate_times(new_start, new_end)

        game = session.game
        if self._has_conflict(game, new_start, new_end, exclude_session_id=session.id):
            raise SessionConflictError(
                "Session overlaps with an existing session.", game_id=game.id
            )

        old_start, old_end = session.start, session.end
        session.start = new_start
        session.end = new_end
        session.reminder_sent = self._within_reminder_horizon(new_start)
        if notify:
            self.outbox.enqueue_game_embed(
                game,
                "edit-session",
                start=_human(new_start),
                end=_human(new_end),
                old_start=_human(old_start),
                old_end=_human(old_end),
            )
        db.session.commit()
        logger.info(f"Session {session.id} updated to {new_start} - {new_end}")
        self._invalidate_stats(game)
        return session

    def get_sessions_needing_reminder(
        self, horizon_hours: int = SESSION_REMINDER_HORIZON_HOURS
    ) -> list[GameSession]:
        """Return sessions starting within the reminder horizon, not yet reminded.

        Args:
            horizon_hours: How far ahead of "now" to look for upcoming sessions.

        Returns:
            List of GameSession instances due a Discord reminder.
        """
        now = now_utc()
        return self.repo.find_due_for_reminder(now, now + timedelta(hours=horizon_hours))

    @staticmethod
    def _within_reminder_horizon(start: datetime) -> bool:
        """Whether a session starting at ``start`` is already inside the reminder window.

        Such a session needs no separate reminder: its participants are being
        notified right now by the add/edit-session embed, and a reminder a few
        minutes later would be noise. Past sessions (logged after being played)
        fall in this case too.

        Args:
            start: Session start datetime.

        Returns:
            True if ``start`` is at most ``SESSION_REMINDER_HORIZON_HOURS`` from now.
        """
        return to_utc(start) <= now_utc() + timedelta(hours=SESSION_REMINDER_HORIZON_HOURS)

    def queue_reminders(self) -> int:
        """Enqueue the reminder of every session entering the reminder horizon.

        Each reminder embed is enqueued in the same transaction that sets
        ``reminder_sent``, so a reminder is never lost nor posted twice; the
        outbox retries a failed send.

        Returns:
            Number of reminders enqueued.
        """
        sessions = self.get_sessions_needing_reminder()
        for session in sessions:
            self.outbox.enqueue_game_embed(
                session.game,
                "session-reminder",
                start=_human(session.start),
                end=_human(session.end),
            )
            session.reminder_sent = True
        db.session.commit()
        return len(sessions)

    def get_by_id_or_404(self, session_id: int) -> GameSession:
        """Get session by ID or abort with 404.

        Args:
            session_id: Session ID.

        Returns:
            GameSession instance.

        Raises:
            NotFound: Flask 404 error.
        """
        return self.repo.get_by_id_or_404(session_id)

    def find_in_range(self, start: datetime, end: datetime) -> list[GameSession]:
        """Find all sessions within a date range.

        Args:
            start: Range start datetime.
            end: Range end datetime.

        Returns:
            List of GameSession instances within the range.
        """
        return self.repo.find_in_range(start, end)

    def get_stats_for_period(self, year: int | None, month: int | None) -> dict:
        """Compute game statistics for a given month.

        Resolves None year/month to the current month, then delegates to the
        cached implementation so the cache key is always a concrete (year, month)
        pair — preventing separate cache entries for the same period when it is
        reached via different URLs.

        Args:
            year: Year to compute stats for, or None for current month.
            month: Month to compute stats for, or None for current month.

        Returns:
            Dict with keys: base_day, last_day, num_os, num_campaign,
            os_games, campaign_games, gm_names.
        """
        if year and month:
            base_day = datetime(year, month, 1, tzinfo=APP_TIMEZONE)
        else:
            today = datetime.now(APP_TIMEZONE)
            base_day = today.replace(day=1)
        return self._compute_stats(base_day.year, base_day.month)

    @cache.memoize(timeout=3600)
    def _compute_stats(self, year: int, month: int) -> dict:
        base_day = datetime(year, month, 1, tzinfo=APP_TIMEZONE)
        last_day = datetime(
            year,
            month,
            calendar.monthrange(year, month)[1],
            23,
            59,
            59,
            999999,
            tzinfo=APP_TIMEZONE,
        )

        sessions = self.find_in_range(base_day, last_day)

        num_os = 0
        num_campaign = 0
        os_games: dict[str, dict] = {}
        campaign_games: dict[str, dict] = {}
        gm_names: list[str] = []

        for session in sessions:
            game = session.game
            # Draft (unpublished) games must never contribute to statistics.
            if game.status == GAME_STATUS_DRAFT:
                continue

            if game.type == "oneshot":
                num_os += 1
                self._accumulate_game(os_games, game)
            else:
                num_campaign += 1
                self._accumulate_game(campaign_games, game)

            gm_names.append(game.gm.name)

        return {
            "base_day": base_day,
            "last_day": last_day,
            "num_os": num_os,
            "num_campaign": num_campaign,
            "os_games": os_games,
            "campaign_games": campaign_games,
            "gm_names": gm_names,
        }

    @classmethod
    def clear_cache(cls) -> None:
        """Drop every cached month of calendar stats.

        ``_compute_stats`` is memoized per (year, month); resetting via the
        class rather than an instance clears every cached month at once, for
        every instance. Used by ``flask clear-cache calendar`` after a manual
        DB fix that bypassed :meth:`create`/:meth:`update`/:meth:`delete`.
        """
        cache.delete_memoized(cls._compute_stats)

    @staticmethod
    def _accumulate_game(bucket: dict[str, dict], game) -> None:
        """Tally one session's game into a system-keyed breakdown bucket.

        Groups games by system name, then by slug, incrementing a per-game
        session ``count`` so a game with several sessions in the month appears
        once with the right tally.

        Args:
            bucket: System-keyed mapping being built (``os_games`` or
                ``campaign_games``); mutated in place.
            game: Game owning the current session.
        """
        system_games = bucket.setdefault(game.system.name, {})
        if game.slug in system_games:
            system_games[game.slug]["count"] += 1
        else:
            system_games[game.slug] = {"name": game.name, "gm": game.gm.name, "count": 1}

    @staticmethod
    def _invalidate_stats(game) -> None:
        """Invalidate dashboard stats for everyone involved in the game.

        A session change shifts the GM's and players' agendas, play hours,
        session counts and rhythm, so their cached dashboard data is dropped.
        """
        from core.services.stats import StatsService

        StatsService().invalidate_for_game(game)

    @staticmethod
    def _validate_times(start: datetime, end: datetime) -> None:
        """Validate a session's start/end pair.

        Ensures the session starts before it ends and does not span an
        implausibly long period. The upper bound guards against date-entry
        typos (e.g. an ``end`` a day, month or year off) that would otherwise be
        stored verbatim and poison play-time statistics.

        Args:
            start: Session start datetime.
            end: Session end datetime.

        Raises:
            ValidationError: If start is not before end, or the duration exceeds
                ``MAX_SESSION_DURATION_HOURS``.
        """
        if start >= end:
            raise ValidationError("Session start must be before end time.")

        if (end - start).total_seconds() / 3600 > MAX_SESSION_DURATION_HOURS:
            raise ValidationError(
                f"Session duration cannot exceed {MAX_SESSION_DURATION_HOURS} hours."
            )

    @staticmethod
    def _has_conflict(game, start_dt, end_dt, exclude_session_id=None):
        for s in game.sessions:
            if exclude_session_id and s.id == exclude_session_id:
                continue
            if intervals_overlap(start_dt, end_dt, s.start, s.end):
                return True
        return False


def _human(value: datetime) -> str:
    """Format a session time for a Discord embed (local wall clock)."""
    return format_local(value, HUMAN_TIMEFORMAT)
