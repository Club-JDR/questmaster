"""Kudos: a thumbs-up, maybe with a short message, left to a member one played with.

Only someone who shared a past session of a non-draft game with the member may
leave one, once per game. Kudos are private: the other members only see how
many a member has; the receiver reads them (and a moderator, to remove one),
the giver reads, rewrites and withdraws the ones they left. A rewritten or
withdrawn message is kept in the application log, for moderation. The receiver
sees each kudos once as a toast and may report it: the report becomes a task of
the admins' todo and hides its message from them.

The gratitude letters share the table and, once delivered, the toasts, the
report and the removal (``core.services.gratitude`` writes and moderates them).
"""

import logging
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError

from config.constants import (
    KUDOS_MESSAGE_MAX_LENGTH,
    KUDOS_REPORT_MAX_LENGTH,
    KUDOS_SORTS,
    KUDOS_UNSEEN_LIMIT,
    TODO_ORIGIN_REPORT_THANKS,
)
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
from core.services.gratitude import is_delivered
from core.services.rate_limit import ALERT_LIMIT, KUDOS_LIMIT, RateLimitService
from core.services.todo import TodoReport, TodoService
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


@dataclass(frozen=True)
class KudosListing:
    """How a list of kudos is read: its order (one of ``KUDOS_SORTS``) and page."""

    sort: str = "date"
    page: int = 1
    per_page: int = 20


def _checked_sort(sort: str | None) -> str:
    """The order of a kudos list, ``date`` when none; refused when unknown."""
    sort = sort or "date"
    if sort not in KUDOS_SORTS:
        raise ValidationError(
            "Unknown order.", field="sort", code="INVALID_SORT", details={"allowed": KUDOS_SORTS}
        )
    return sort


def _not_found(kudos_id: int) -> NotFoundError:
    """The error for a kudos that does not exist, or is not the caller's."""
    return NotFoundError("Kudos not found.", resource_type="Kudos", resource_id=kudos_id)


def _quote(text: str) -> str:
    """Quote every line of a text, so none reads as the surrounding report."""
    return "\n".join(f"> {line}" for line in text.splitlines())


class KudosService:
    """Leave, rewrite, withdraw, report and read the kudos members leave each other."""

    def __init__(
        self,
        repository: KudosRepository | None = None,
        game_repository: GameRepository | None = None,
        todos: TodoService | None = None,
    ):
        self.repo = repository or KudosRepository()
        self.games = game_repository or GameRepository()
        self.users = UserRepository()
        self.todos = todos or TodoService()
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

    def received(
        self, receiver_id: str, viewer_id: str, listing: KudosListing, can_moderate: bool
    ) -> Pagination:
        """A member's kudos: private, read by the member themselves or a moderator.

        Args:
            receiver_id: The member.
            viewer_id: Who reads them.
            listing: Order and page.
            can_moderate: Whether the viewer holds ``moderation.manage``.

        Returns:
            Pagination of kudos, the giver, receiver and game loaded.

        Raises:
            NotFoundError: If the member does not exist.
            UnauthorizedError: If the viewer is someone else (``KUDOS_PRIVATE``).
            ValidationError: If the order is unknown (``INVALID_SORT``).
        """
        self.users.get_by_id_or_404(receiver_id)
        if viewer_id != receiver_id and not can_moderate:
            raise UnauthorizedError(
                "A member's kudos are theirs to read.", code="KUDOS_PRIVATE", action="kudos"
            )
        sort = _checked_sort(listing.sort)
        return self.repo.received(receiver_id, sort, listing.page, listing.per_page)

    def sent(self, giver_id: str, listing: KudosListing) -> Pagination:
        """The kudos a member left, to rewrite or withdraw them.

        Args:
            giver_id: The member.
            listing: Order and page.

        Returns:
            Pagination of kudos, the giver, receiver and game loaded.

        Raises:
            ValidationError: If the order is unknown (``INVALID_SORT``).
        """
        sort = _checked_sort(listing.sort)
        return self.repo.sent(giver_id, sort, listing.page, listing.per_page)

    def count(self, receiver_id: str) -> int:
        """How many kudos a member has (the only figure the other members see).

        Args:
            receiver_id: The member.

        Returns:
            The count.
        """
        return self.repo.count_received(receiver_id)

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

        The message it replaces goes to the application log, for moderation.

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
        cleaned = _clean_message(message)
        if cleaned == kudos.message:
            return kudos
        self.rate_limits.hit(KUDOS_LIMIT, giver_id)
        previous, kudos.message = kudos.message, cleaned
        db.session.commit()
        logger.info("Kudos %s rewritten by its giver; it read: %r", kudos_id, previous)
        return kudos

    def withdraw(self, kudos_id: int, actor_id: str, *, can_moderate: bool = False) -> None:
        """Delete a kudos: its giver withdraws it, or a moderator removes it.

        Its message goes to the application log, for moderation.

        Args:
            kudos_id: The kudos.
            actor_id: Who asks.
            can_moderate: Whether they hold ``moderation.manage``.

        Raises:
            NotFoundError: If it does not exist, or is not theirs to delete.
        """
        kudos = self._get(kudos_id)
        if kudos.giver_id != actor_id and not can_moderate:
            raise _not_found(kudos_id)
        message = kudos.message
        self.repo.delete(kudos)
        db.session.commit()
        who = "its giver" if kudos.giver_id == actor_id else "a moderator"
        logger.info("Kudos %s removed by %s; it read: %r", kudos_id, who, message)

    def report(self, kudos_id: int, receiver_id: str, reason: str | None) -> Kudos:
        """Report a kudos to the admins (its receiver only); its message is hidden from them.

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
        self.todos.add_report(_report(kudos, detail))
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
            raise _not_found(kudos_id)
        return kudos

    def _own(self, kudos_id: int, giver_id: str) -> Kudos:
        kudos = self._get(kudos_id)
        # A letter is rewritten through its campaign's rules (GratitudeService).
        if kudos.giver_id != giver_id or kudos.is_letter:
            raise _not_found(kudos_id)
        return kudos

    def _received(self, kudos_id: int, receiver_id: str) -> Kudos:
        kudos = self._get(kudos_id)
        if kudos.receiver_id != receiver_id or not is_delivered(kudos):
            raise _not_found(kudos_id)
        return kudos


def _report(kudos: Kudos, reason: str) -> TodoReport:
    """A reported kudos or letter, for the admins (its writer named, even anonymous)."""
    facts = [f"Motif : {reason}"] if reason else []
    links = [{"kind": "thanks", "url": f"/membres/{kudos.receiver_id}/?onglet=remerciements"}]
    if kudos.is_letter:
        title = "Signalement d'une lettre de gratitude"
        facts.append(f"Campagne : {kudos.campaign.name}")
        if kudos.anonymous:
            facts.append("Lettre envoyée anonymement")
    else:
        title = "Signalement d'un remerciement"
        facts.append(f"Partie : {kudos.game.name if kudos.game else 'supprimée'}")
        if kudos.game:
            links.append({"kind": "game", "url": f"/annonces/{kudos.game.slug}/"})
    return TodoReport(
        title,
        _quote(kudos.message) if kudos.message else "(pouce sans message)",
        kudos.receiver_id,
        kudos.giver_id,
        facts=tuple(facts),
        links=tuple(links),
        origin=TODO_ORIGIN_REPORT_THANKS,
    )
