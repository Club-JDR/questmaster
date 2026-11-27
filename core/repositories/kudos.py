"""Kudos repository: the thumbs-up members leave each other."""

from sqlalchemy import func
from sqlalchemy.orm import joinedload

from core.models import Kudos
from core.repositories.base import BaseRepository, Pagination, paginate_query


class KudosRepository(BaseRepository[Kudos]):
    """Data access for kudos (query-only, no commits)."""

    model_class = Kudos

    def _with_people(self):
        return self.session.query(Kudos).options(joinedload(Kudos.giver), joinedload(Kudos.game))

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

    def received(self, receiver_id: str, page: int, per_page: int, *, hidden: bool) -> Pagination:
        """A member's kudos, newest first.

        Args:
            receiver_id: The member.
            page: Page number (1-based).
            per_page: Items per page.
            hidden: Whether the ones they hid are included.

        Returns:
            Pagination of kudos, the giver and game loaded.
        """
        query = self._with_people().filter(Kudos.receiver_id == receiver_id)
        if not hidden:
            query = query.filter(Kudos.hidden_at.is_(None))
        return paginate_query(query.order_by(Kudos.created_at.desc()), page, per_page)

    def count_received(self, receiver_id: str) -> tuple[int, int]:
        """How many kudos a member has, and how many carry a message they did not hide.

        Args:
            receiver_id: The member.

        Returns:
            ``(total, with_message)``.
        """
        with_message = func.count(Kudos.id).filter(
            Kudos.message.isnot(None), Kudos.message != "", Kudos.hidden_at.is_(None)
        )
        total, shown = (
            self.session.query(func.count(Kudos.id), with_message)
            .filter(Kudos.receiver_id == receiver_id)
            .one()
        )
        return total, shown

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
            .order_by(Kudos.created_at.desc())
            .all()
        )

    def unseen(self, receiver_id: str, limit: int) -> list[Kudos]:
        """A member's kudos whose toast they have not dismissed, newest first.

        Args:
            receiver_id: The member.
            limit: Most kudos returned.

        Returns:
            Those kudos, the giver and game loaded.
        """
        return (
            self._with_people()
            .filter(Kudos.receiver_id == receiver_id, Kudos.seen_at.is_(None))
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
            .filter(Kudos.receiver_id == receiver_id, Kudos.seen_at.is_(None))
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
            .filter(Kudos.receiver_id == receiver_id, Kudos.seen_at.is_(None))
            .update({Kudos.seen_at: when}, synchronize_session=False)
        )
