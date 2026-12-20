"""A campaign's pause: no reminders, a message in its channel, resumed by hand or on a set day."""

import logging
from datetime import date

from config.constants import EVENT_ACTION_EDIT, GAME_TYPE_CAMPAIGN, PAUSE_END_HOUR
from core.exceptions import NotFoundError, QuestMasterError, ValidationError
from core.extensions import db
from core.models import Game
from core.repositories.game import GameRepository
from core.utils.logger import log_game_event
from core.utils.timezone import now_utc, to_local

logger = logging.getLogger(__name__)


class GamePauseService:
    """Pause and resume campaigns (website, API, slash commands, the channel's button)."""

    def __init__(self, repository=None, outbox=None):
        from core.services.discord_outbox import DiscordOutboxService

        self.repo = repository or GameRepository()
        self.outbox = outbox or DiscordOutboxService()

    def pause(self, slug: str, until: date | None = None, user_id: str | None = None) -> Game:
        """Pause a campaign, or change the return day of a paused one.

        Its registrations and its sessions are left as they are. Asking again for
        the pause it already has changes nothing.

        Args:
            slug: Game slug.
            until: The day it resumes by itself; None: until someone resumes it.
            user_id: ID of the user pausing it.

        Returns:
            The paused game.

        Raises:
            NotFoundError: If the game doesn't exist.
            ValidationError: Code ``INVALID_STATUS`` for a draft or an archived game,
                ``NOT_A_CAMPAIGN`` for a one-shot, ``INVALID_PAUSE_DATE`` for a return
                day that is not to come.
        """
        game = self._lock(slug)
        self._ensure_pausable(game, until)
        changed = game.paused_at is not None
        if changed and game.paused_until == until:
            return game
        game.paused_at = game.paused_at or now_utc()
        game.paused_until = until
        self.outbox.enqueue("announce_game_pause", {"game_id": game.id}, game_id=game.id)
        what = "La pause de la campagne a été modifiée" if changed else "La campagne est en pause"
        how_long = f"jusqu'au {until:%d/%m/%Y}" if until else "sans date de reprise"
        log_game_event(EVENT_ACTION_EDIT, game.id, f"{what} : {how_long}.", user_id=user_id)
        db.session.commit()
        logger.info(f"Game {game.id} paused until {until}")
        return game

    def resume(self, slug: str, user_id: str | None = None) -> Game:
        """End a campaign's pause; nothing changes for a game that is not paused.

        Args:
            slug: Game slug.
            user_id: ID of the user resuming it (None: its return day has come).

        Returns:
            The game.

        Raises:
            NotFoundError: If the game doesn't exist.
        """
        game = self._lock(slug)
        self._resume(game, user_id)
        return game

    def resume_due(self) -> int:
        """Resume the campaigns whose return day has come, from ``PAUSE_END_HOUR`` on.

        Each in its own transaction: one that fails is tried again on the next run.

        Returns:
            Number of campaigns resumed.
        """
        now = to_local(now_utc())
        if now.hour < PAUSE_END_HOUR:
            return 0
        resumed = 0
        for slug in self.repo.find_pause_ended_slugs(now.date()):
            try:
                game = self._lock(slug)
                # Its GM may have put the day off since the query.
                if game.paused_until is None or game.paused_until > now.date():
                    db.session.rollback()
                    continue
                self._resume(game, None)
                resumed += 1
            except QuestMasterError:
                db.session.rollback()
                logger.exception(f"Game {slug} could not be resumed")
        return resumed

    @staticmethod
    def clear(game: Game) -> None:
        """Forget a game's pause, without a word nor a commit (it resumes or is archived).

        Args:
            game: The game.
        """
        game.paused_at = None
        game.paused_until = None
        game.pause_msg_id = None

    def _resume(self, game: Game, user_id: str | None) -> None:
        """End a locked game's pause, if it has one (commits)."""
        if game.paused_at is None:
            return
        payload = {"game_id": game.id, "message_id": game.pause_msg_id}
        self.clear(game)
        self.outbox.enqueue("announce_game_resume", payload, game_id=game.id)
        log_game_event(EVENT_ACTION_EDIT, game.id, "La campagne a repris.", user_id=user_id)
        db.session.commit()
        logger.info(f"Game {game.id} resumed")

    def _lock(self, slug: str) -> Game:
        """Get a game by slug, its row locked until the commit."""
        found = self.repo.get_by_slug(slug)
        game = self.repo.get_for_update(found.id) if found else None
        if game is None:
            raise NotFoundError("Game not found", resource_type="Game", resource_id=slug)
        return game

    @staticmethod
    def _ensure_pausable(game: Game, until: date | None) -> None:
        """Refuse to pause what is not a running campaign, or until a day already there."""
        if game.status in ("draft", "archived"):
            raise ValidationError(
                f"Cannot pause a game that is {game.status}.",
                field="status",
                code="INVALID_STATUS",
                details={"status": game.status},
            )
        if game.type != GAME_TYPE_CAMPAIGN:
            raise ValidationError(
                "Only a campaign can be paused.", field="type", code="NOT_A_CAMPAIGN"
            )
        if until is not None and until <= to_local(now_utc()).date():
            raise ValidationError(
                "The return day must be to come.", field="until", code="INVALID_PAUSE_DATE"
            )
