"""GameSession service for play session management."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from config.constants import (
    CALENDAR_RANGE_MAX_DAYS,
    EVENT_ACTION_CREATE_SESSION,
    EVENT_ACTION_DELETE_SESSION,
    EVENT_ACTION_EDIT_SESSION,
    HUMAN_TIMEFORMAT,
    MAX_SESSION_DURATION_HOURS,
    SESSION_REMINDER_HORIZON_HOURS,
)
from core.exceptions import NotFoundError, SessionConflictError, ValidationError
from core.extensions import db
from core.models import GameSession
from core.repositories.game_session import GameSessionRepository
from core.utils.logger import log_game_event
from core.utils.scheduling import intervals_overlap
from core.utils.timezone import format_local, now_utc, to_utc

if TYPE_CHECKING:
    from core.models import Game

logger = logging.getLogger(__name__)


class GameSessionService:
    """Service layer for GameSession operations.

    Handles session creation, deletion, updates, and conflict detection.
    With ``notify=True``, the session embed posted in the game channel is
    enqueued in the Discord outbox, in the same transaction as the change. With
    ``actor_id``, the change is a person's action (website, API, slash command)
    and is recorded in the game's event log under their id.
    """

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}>"

    def __init__(self, repository=None, outbox=None):
        from core.services.discord_outbox import DiscordOutboxService

        self.repo = repository or GameSessionRepository()
        self.outbox = outbox or DiscordOutboxService()

    def create(
        self,
        game: Game,
        start: datetime,
        end: datetime,
        *,
        notify: bool = False,
        actor_id: str | None = None,
        commit: bool = True,
    ) -> GameSession:
        """Create a new game session.

        Args:
            game: Game instance to add the session to.
            start: Session start datetime.
            end: Session end datetime.
            notify: Announce the session in the game channel (``add-session``
                embed). Refused for a draft: it has no channel yet, its first
                session is created when it is published.
            actor_id: User adding the session, recorded in the event log.
            commit: Commit (default). False only flushes, for a caller owning
                the transaction (``GameService.publish``): it then commits,
                logs and invalidates the stats itself.

        Returns:
            Created GameSession instance.

        Raises:
            ValidationError: If start >= end, the session is too long, or (code
                ``GAME_DRAFT``) a draft gets an announced session.
            SessionConflictError: If the session overlaps with an existing one.
        """
        if notify and game.status == "draft":
            raise ValidationError(
                "Cannot add a session to a draft; publish the game first.",
                field="status",
                code="GAME_DRAFT",
            )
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
        if actor_id is not None:
            log_game_event(
                EVENT_ACTION_CREATE_SESSION,
                game.id,
                f"Une session a été créée du {_human(start)} au {_human(end)}.",
                user_id=actor_id,
            )
        if not commit:
            db.session.flush()
            return session
        db.session.commit()
        logger.info(f"Session added for game {game.id} from {start} to {end}")
        self.invalidate_stats(game)
        return session

    def delete(
        self, session: GameSession, *, notify: bool = False, actor_id: str | None = None
    ) -> None:
        """Delete a game session.

        Args:
            session: GameSession instance to delete.
            notify: Announce the cancellation in the game channel (``del-session`` embed).
            actor_id: User deleting the session, recorded in the event log.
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
        if actor_id is not None:
            log_game_event(
                EVENT_ACTION_DELETE_SESSION,
                game_id,
                f"Une session a été supprimée du {_human(start)} au {_human(end)}.",
                user_id=actor_id,
            )
        db.session.commit()
        logger.info(f"Session removed for game {game_id} from {start} to {end}")
        self.invalidate_stats(game)

    def update(
        self,
        session: GameSession,
        new_start: datetime,
        new_end: datetime,
        *,
        notify: bool = False,
        actor_id: str | None = None,
        commit: bool = True,
    ) -> GameSession:
        """Update a session's start/end times.

        Recomputes ``reminder_sent``: the prior reminder decision no longer
        applies to the new time (see ``_within_reminder_horizon``).

        Args:
            session: Existing GameSession instance.
            new_start: New start datetime.
            new_end: New end datetime.
            notify: Announce the new times in the game channel (``edit-session`` embed).
            actor_id: User rescheduling the session, recorded in the event log.
            commit: Commit (default). False only flushes (the event included), for a
                caller owning the transaction (``GameService.update``): it then
                commits and invalidates the stats itself.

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
        if actor_id is not None:
            log_game_event(
                EVENT_ACTION_EDIT_SESSION,
                game.id,
                f"Une session a été éditée : {_human(old_start)} → {_human(old_end)}, "
                f"remplacée par {_human(new_start)} → {_human(new_end)}.",
                user_id=actor_id,
            )
        if commit:
            db.session.commit()
        else:
            db.session.flush()
        logger.info(f"Session {session.id} updated to {new_start} - {new_end}")
        if commit:
            self.invalidate_stats(game)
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
        """Get session by ID, which must exist.

        Args:
            session_id: Session ID.

        Returns:
            GameSession instance.

        Raises:
            NotFoundError: If it does not.
        """
        return self.repo.get_by_id_or_404(session_id)

    def get_for_game(self, game: Game, session_id: int) -> GameSession:
        """Get a session of a given game.

        Being allowed to manage a game only grants control over its own
        sessions: a foreign session id is reported as missing, never returned
        (no IDOR through the session id).

        Args:
            game: The game the session must belong to.
            session_id: Session ID.

        Returns:
            The GameSession instance.

        Raises:
            NotFoundError: If no such session exists under this game.
        """
        session = self.repo.get_by_id(session_id)
        if session is None or session.game_id != game.id:
            raise NotFoundError(
                "Session not found for this game.",
                resource_type="GameSession",
                resource_id=session_id,
            )
        return session

    def find_in_range(self, start: datetime, end: datetime) -> list[GameSession]:
        """Find the sessions that start within a date range, whenever they end.

        The range is the public calendar's: at most ``CALENDAR_RANGE_MAX_DAYS``,
        so that an anonymous request cannot ask for the whole history at once.

        Args:
            start: Range start datetime (inclusive).
            end: Range end datetime (exclusive).

        Returns:
            List of GameSession instances starting in the range.

        Raises:
            ValidationError: If the range ends before it starts, or is too wide
                (``RANGE_TOO_WIDE``).
        """
        if end < start:
            raise ValidationError("The range ends before it starts.", field="end")
        if end - start > timedelta(days=CALENDAR_RANGE_MAX_DAYS):
            raise ValidationError(
                "The range is too wide.",
                field="end",
                code="RANGE_TOO_WIDE",
                details={"max_days": CALENDAR_RANGE_MAX_DAYS},
            )
        return self.repo.find_in_range(start, end)

    @staticmethod
    def invalidate_stats(game) -> None:
        """Invalidate the cached stats a session change affects.

        A session change shifts the GM's and players' agendas, play hours,
        session counts and rhythm, and the club-wide figures of ``/stats/``.
        """
        from core.services.stats import StatsService

        StatsService().invalidate_for_game(game)
        StatsService.invalidate_club()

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
