"""Kudos repository: the thumbs-up members leave each other.

The gratitude letters share the table (``campaign_id`` set): the kudos lists and
counts leave them out, the toasts take the ones delivered (see
``core.repositories.gratitude``).
"""

from sqlalchemy import func
from sqlalchemy.orm import Query, joinedload

from core.models import Game, Kudos, User
from core.repositories.base import BaseRepository, Pagination, paginate_query
from core.repositories.gratitude import delivered_to_receiver

KUDOS_ONLY = Kudos.campaign_id.is_(None)


def _ordered(query: Query, sort: str, other_id) -> Query:
    """Order a kudos list by date (newest first), game name or the other member's name.

    By game or member, the kudos of one game or member follow each other (ties
    broken by id, so two games of the same name stay apart), newest first; the
    kudos of a deleted game come last.
    """
    newest = (Kudos.created_at.desc(), Kudos.id.desc())
    if sort == "game":
        query = query.outerjoin(Game, Game.id == Kudos.game_id)
        return query.order_by(Game.name.asc().nulls_last(), Game.id, *newest)
    if sort == "member":
        query = query.join(User, User.id == other_id)
        return query.order_by(func.lower(User.name), User.id, *newest)
    return query.order_by(*newest)


class KudosRepository(BaseRepository[Kudos]):
    """Data access for kudos (query-only, no commits)."""

    model_class = Kudos

    def _with_people(self):
        return self.session.query(Kudos).options(
            joinedload(Kudos.giver), joinedload(Kudos.receiver), joinedload(Kudos.game)
        )

    def find(self, giver_id: str, receiver_id: str, game_id: int) -> Kudos | None:
        """The kudos a giver left a member for a game, if any.

        Args:
            giver_id: Who left it.
            receiver_id: Who it is for.
            game_id: The game.

        Returns:
            The kudos, or None.
        """
        return (
            self.session.query(Kudos)
            .filter_by(giver_id=giver_id, receiver_id=receiver_id, game_id=game_id)
            .first()
        )

    def received(self, receiver_id: str, sort: str, page: int, per_page: int) -> Pagination:
        """A member's kudos, in the order asked.

        Args:
            receiver_id: The member.
            sort: ``date`` (newest first), ``game`` or ``member`` (the giver), by name.
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of kudos, the giver, receiver and game loaded.
        """
        query = self._with_people().filter(Kudos.receiver_id == receiver_id, KUDOS_ONLY)
        return paginate_query(_ordered(query, sort, Kudos.giver_id), page, per_page)

    def sent(self, giver_id: str, sort: str, page: int, per_page: int) -> Pagination:
        """The kudos a member left, in the order asked.

        Args:
            giver_id: The member.
            sort: ``date`` (newest first), ``game`` or ``member`` (the receiver), by name.
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of kudos, the giver, receiver and game loaded.
        """
        query = self._with_people().filter(Kudos.giver_id == giver_id, KUDOS_ONLY)
        return paginate_query(_ordered(query, sort, Kudos.receiver_id), page, per_page)

    def count_received(self, receiver_id: str) -> int:
        """How many kudos a member has.

        Args:
            receiver_id: The member.

        Returns:
            The count.
        """
        return (
            self.session.query(func.count(Kudos.id))
            .filter(Kudos.receiver_id == receiver_id, KUDOS_ONLY)
            .scalar()
        )

    def given(self, giver_id: str, receiver_id: str) -> list[Kudos]:
        """The kudos one member left another.

        Args:
            giver_id: Who left them.
            receiver_id: Who they are for.

        Returns:
            Those kudos, newest first.
        """
        return (
            self.session.query(Kudos)
            .filter_by(giver_id=giver_id, receiver_id=receiver_id)
            .filter(KUDOS_ONLY)
            .order_by(Kudos.created_at.desc())
            .all()
        )

    def unseen(self, receiver_id: str, limit: int) -> list[Kudos]:
        """A member's kudos and delivered letters whose toast they have not dismissed, newest first.

        Args:
            receiver_id: The member.
            limit: Most kudos returned.

        Returns:
            Those kudos, the giver, game and campaign loaded.
        """
        return (
            self._with_people()
            .options(joinedload(Kudos.campaign))
            .filter(
                Kudos.receiver_id == receiver_id,
                Kudos.seen_at.is_(None),
                delivered_to_receiver(),
            )
            .order_by(Kudos.created_at.desc())
            .limit(limit)
            .all()
        )

    def count_unseen(self, receiver_id: str) -> int:
        """How many of a member's kudos still wait for their toast to be dismissed.

        Args:
            receiver_id: The member.

        Returns:
            The count.
        """
        return (
            self.session.query(func.count(Kudos.id))
            .filter(
                Kudos.receiver_id == receiver_id,
                Kudos.seen_at.is_(None),
                delivered_to_receiver(),
            )
            .scalar()
        )

    def mark_all_seen(self, receiver_id: str, when) -> int:
        """Mark every unseen kudos of a member as seen.

        Args:
            receiver_id: The member.
            when: The instant recorded.

        Returns:
            How many were marked.
        """
        return (
            self.session.query(Kudos)
            .filter(
                Kudos.receiver_id == receiver_id,
                Kudos.seen_at.is_(None),
                delivered_to_receiver(),
            )
            .update({Kudos.seen_at: when}, synchronize_session=False)
        )
