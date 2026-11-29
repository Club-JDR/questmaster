"""Kudos: a thumbs-up, maybe with a short message, left to a member one played with.

Only someone who shared a past session of a non-draft game with the member may
leave one, once per game. The receiver sees each one once as a toast, may hide
it from their profile, and may report it: the report goes to the admins'
Discord channel (a person-composed message, sent inline) and hides it.
"""

import logging

from sqlalchemy.exc import IntegrityError

from config.constants import (
    EMBED_COLOR_RED,
    KUDOS_MESSAGE_MAX_LENGTH,
    KUDOS_REPORT_MAX_LENGTH,
    KUDOS_UNSEEN_LIMIT,
)
from config.settings import Settings
from core.exceptions import (
    DuplicateKudosError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)
from core.extensions import db
from core.models import Game, Kudos
from core.repositories.base import Pagination
from core.repositories.game import GameRepository
from core.repositories.kudos import KudosRepository
from core.repositories.user import UserRepository
from core.services.discord import DiscordService
from core.services.rate_limit import ALERT_LIMIT, KUDOS_LIMIT, RateLimitService
from core.services.setting import SettingsService
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)

KUDOS_UNIQUE_CONSTRAINT = "uq_kudos_giver_game"


def _clean_message(message: str | None) -> str | None:
    """A kudos message trimmed, None when empty; refused when too long."""
    cleaned = (message or "").strip()
    if len(cleaned) > KUDOS_MESSAGE_MAX_LENGTH:
        raise ValidationError(
            "Kudos message is too long.",
            field="message",
            code="MESSAGE_TOO_LONG",
            details={"limit": KUDOS_MESSAGE_MAX_LENGTH},
        )
    return cleaned or None


def _quote(text: str) -> str:
    """Quote every line of a text for Discord, so none reads as the surrounding message."""
    return "\n".join(f"> {line}" for line in text.splitlines())


class KudosService:
    """Leave, change, hide, report and read the kudos members leave each other."""

    def __init__(
        self,
        repository: KudosRepository | None = None,
        game_repository: GameRepository | None = None,
        discord: DiscordService | None = None,
    ):
        self.repo = repository or KudosRepository()
        self.games = game_repository or GameRepository()
        self.users = UserRepository()
        self.discord = discord or DiscordService()
        self.rate_limits = RateLimitService()

    # ------------------------------------------------------------------ reads

    def shared_games(self, giver_id: str, receiver_id: str) -> list[Game]:
        """The games one member may thank another for: played together, latest first.

        Args:
            giver_id: Who would leave the kudos.
            receiver_id: Who it would be for.

        Returns:
            The non-draft games both took part in with a session already started
            (none for oneself).
        """
        if giver_id == receiver_id:
            return []
        return self.games.find_shared_played(giver_id, receiver_id, now_utc())

    def board(self, receiver_id: str, viewer_id: str, page: int, per_page: int) -> Pagination:
        """A member's kudos, newest first: the hidden ones for themselves only.

        Args:
            receiver_id: The member.
            viewer_id: Who reads them.
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of kudos, the giver and game loaded.

        Raises:
            NotFoundError: If the member does not exist.
        """
        self.users.get_by_id_or_404(receiver_id)
        return self.repo.received(receiver_id, page, per_page, hidden=viewer_id == receiver_id)

    def summary(self, receiver_id: str) -> dict:
        """How many kudos a member has.

        Args:
            receiver_id: The member.

        Returns:
            ``{"count", "with_message"}`` (messages they hid are not counted).
        """
        total, with_message = self.repo.count_received(receiver_id)
        return {"count": total, "with_message": with_message}

    def given(self, giver_id: str, receiver_id: str) -> list[Kudos]:
        """The kudos one member already left another.

        Args:
            giver_id: Who left them.
            receiver_id: Who they are for.

        Returns:
            Those kudos, newest first.
        """
        return self.repo.given(giver_id, receiver_id)

    def unseen(self, receiver_id: str) -> list[Kudos]:
        """A member's kudos whose toast is still to show, newest first.

        Args:
            receiver_id: The member.

        Returns:
            At most ``KUDOS_UNSEEN_LIMIT`` kudos.
        """
        return self.repo.unseen(receiver_id, KUDOS_UNSEEN_LIMIT)

    def count_unseen(self, receiver_id: str) -> int:
        """How many toasts of kudos a member has yet to dismiss.

        Args:
            receiver_id: The member.

        Returns:
            The count.
        """
        return self.repo.count_unseen(receiver_id)

    # ----------------------------------------------------------------- writes

    def give(self, giver_id: str, receiver_id: str, game_id: int, message: str | None) -> Kudos:
        """Leave a member a kudos for a game played together.

        Args:
            giver_id: Who leaves it.
            receiver_id: Who it is for.
            game_id: The game it thanks for.
            message: Optional plain text (``KUDOS_MESSAGE_MAX_LENGTH`` at most).

        Returns:
            The new kudos.

        Raises:
            ValidationError: If it is for oneself (``SELF_KUDOS``) or the message
                is too long (``MESSAGE_TOO_LONG``).
            NotFoundError: If the member does not exist.
            UnauthorizedError: If they did not play that game together (``NOT_TABLEMATE``).
            DuplicateKudosError: If the giver already thanked them for it.
            RateLimitedError: If the giver left kudos too often.
        """
        if giver_id == receiver_id:
            raise ValidationError("You cannot leave yourself a kudos.", code="SELF_KUDOS")
        self.users.get_by_id_or_404(receiver_id)
        cleaned = _clean_message(message)
        if game_id not in {game.id for game in self.shared_games(giver_id, receiver_id)}:
            raise UnauthorizedError(
                "You did not play this game together.", code="NOT_TABLEMATE", action="kudos"
            )
        if self.repo.find(giver_id, receiver_id, game_id):
            raise DuplicateKudosError("You already left a kudos for this game.")
        self.rate_limits.hit(KUDOS_LIMIT, giver_id)
        try:
            kudos = self.repo.add(
                Kudos(giver_id=giver_id, receiver_id=receiver_id, game_id=game_id, message=cleaned)
            )
            db.session.commit()
        except IntegrityError as error:
            # Two quick clicks: both passed the check above, the second insert loses.
            db.session.rollback()
            if getattr(error.orig.diag, "constraint_name", None) != KUDOS_UNIQUE_CONSTRAINT:
                raise
            raise DuplicateKudosError("You already left a kudos for this game.") from error
        logger.info("Kudos %s left for a game played together", kudos.id)
        return kudos

    def update(self, kudos_id: int, giver_id: str, message: str | None) -> Kudos:
        """Rewrite the message of a kudos one left (its game stays).

        Args:
            kudos_id: The kudos.
            giver_id: Who asks: only its giver may.
            message: The new text, or None/empty for a thumb alone.

        Returns:
            The kudos.

        Raises:
            NotFoundError: If it does not exist or is someone else's.
            ValidationError: If the message is too long.
            RateLimitedError: If the giver wrote kudos too often.
        """
        kudos = self._own(kudos_id, giver_id)
        kudos.message = _clean_message(message)
        self.rate_limits.hit(KUDOS_LIMIT, giver_id)
        db.session.commit()
        return kudos

    def withdraw(self, kudos_id: int, actor_id: str, *, can_moderate: bool = False) -> None:
        """Delete a kudos: its giver withdraws it, or a moderator removes it.

        Args:
            kudos_id: The kudos.
            actor_id: Who asks.
            can_moderate: Whether they hold ``moderation.manage``.

        Raises:
            NotFoundError: If it does not exist, or is not theirs to delete.
        """
        kudos = self._get(kudos_id)
        if kudos.giver_id != actor_id and not can_moderate:
            raise NotFoundError("Kudos not found.", resource_type="Kudos", resource_id=kudos_id)
        self.repo.delete(kudos)
        db.session.commit()
        if kudos.giver_id != actor_id:
            logger.info("Kudos %s removed by a moderator", kudos_id)

    def set_hidden(self, kudos_id: int, receiver_id: str, hidden: bool) -> Kudos:
        """Hide a kudos from one's profile, or show it again (the thumb still counts).

        Args:
            kudos_id: The kudos.
            receiver_id: Who asks: only its receiver may.
            hidden: Whether it is hidden.

        Returns:
            The kudos.

        Raises:
            NotFoundError: If it does not exist or is not theirs.
        """
        kudos = self._received(kudos_id, receiver_id)
        kudos.hidden_at = now_utc() if hidden else None
        db.session.commit()
        return kudos

    def report(self, kudos_id: int, receiver_id: str, reason: str | None) -> Kudos:
        """Report a kudos to the admins (its receiver only); it is hidden at once.

        Args:
            kudos_id: The kudos.
            receiver_id: Who reports it.
            reason: Optional detail (``KUDOS_REPORT_MAX_LENGTH`` at most).

        Returns:
            The kudos.

        Raises:
            NotFoundError: If it does not exist or is not theirs.
            ValidationError: If the reason is too long.
            RateLimitedError: If they reported too often.
            DiscordAPIError: If the Discord request fails.
        """
        kudos = self._received(kudos_id, receiver_id)
        detail = (reason or "").strip()
        if len(detail) > KUDOS_REPORT_MAX_LENGTH:
            raise ValidationError(
                "Report reason is too long.",
                field="reason",
                code="MESSAGE_TOO_LONG",
                details={"limit": KUDOS_REPORT_MAX_LENGTH},
            )
        self.rate_limits.hit(ALERT_LIMIT, receiver_id)
        self.discord.send_embed(self._report_embed(kudos, detail), self._admin_channel())
        now = now_utc()
        kudos.reported_at = now
        kudos.hidden_at = kudos.hidden_at or now
        db.session.commit()
        return kudos

    def mark_seen(self, kudos_id: int, receiver_id: str) -> None:
        """Record that a kudos' toast was dismissed.

        Args:
            kudos_id: The kudos.
            receiver_id: Who dismissed it: only its receiver may.

        Raises:
            NotFoundError: If it does not exist or is not theirs.
        """
        kudos = self._received(kudos_id, receiver_id)
        if kudos.seen_at is None:
            kudos.seen_at = now_utc()
            db.session.commit()

    def mark_all_seen(self, receiver_id: str) -> int:
        """Dismiss every waiting toast of a member's kudos.

        Args:
            receiver_id: The member.

        Returns:
            How many were dismissed.
        """
        count = self.repo.mark_all_seen(receiver_id, now_utc())
        db.session.commit()
        return count

    # ---------------------------------------------------------------- helpers

    def _get(self, kudos_id: int) -> Kudos:
        kudos = self.repo.get_by_id(kudos_id)
        if kudos is None:
            raise NotFoundError("Kudos not found.", resource_type="Kudos", resource_id=kudos_id)
        return kudos

    def _own(self, kudos_id: int, giver_id: str) -> Kudos:
        kudos = self._get(kudos_id)
        if kudos.giver_id != giver_id:
            raise NotFoundError("Kudos not found.", resource_type="Kudos", resource_id=kudos_id)
        return kudos

    def _received(self, kudos_id: int, receiver_id: str) -> Kudos:
        kudos = self._get(kudos_id)
        if kudos.receiver_id != receiver_id:
            raise NotFoundError("Kudos not found.", resource_type="Kudos", resource_id=kudos_id)
        return kudos

    @staticmethod
    def _admin_channel() -> str:
        return SettingsService().get("ADMIN_CHANNEL_ID")

    @staticmethod
    def _report_embed(kudos: Kudos, reason: str) -> dict:
        game = (
            f"{Settings.QUESTMASTER_BASE_URL}/annonces/{kudos.game.slug}"
            if kudos.game
            else "(supprimée)"
        )
        lines = [
            f"**Signalement de <@{kudos.receiver_id}>** sur un remerciement de "
            f"<@{kudos.giver_id}> :",
            _quote(kudos.message) if kudos.message else "(pouce sans message)",
            f"**Annonce :** {game}",
            f"**Profil :** {Settings.QUESTMASTER_BASE_URL}/membres/{kudos.receiver_id}/?onglet=remerciements",
        ]
        if reason:
            lines.insert(2, f"**Motif :** {reason}")
        return {
            "title": "Signalement d'un remerciement",
            "color": EMBED_COLOR_RED,
            "description": "\n".join(lines),
        }
