"""Decision repository: the admins' votes."""

from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload

from core.models import Decision, DecisionEdit, DecisionEditVote, DecisionVote
from core.repositories.base import BaseRepository, Pagination, paginate_query


class DecisionRepository(BaseRepository[Decision]):
    """Data access for the admins' decisions (query-only, no commits)."""

    model_class = Decision

    def get_locked(self, decision_id: int) -> Decision | None:
        """A decision, its row locked until the commit: votes are counted one at a time.

        Args:
            decision_id: The decision.

        Returns:
            The decision as it is now, or None.
        """
        return self.session.get(
            Decision, decision_id, with_for_update=True, populate_existing=True
        )

    def list_latest(self, page: int, per_page: int) -> Pagination:
        """A page of decisions, the latest first.

        Args:
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of decisions, their author, votes and edits loaded.
        """
        query = (
            self.session.query(Decision)
            .options(
                joinedload(Decision.created_by),
                selectinload(Decision.votes).joinedload(DecisionVote.user),
                selectinload(Decision.edits).options(
                    joinedload(DecisionEdit.user),
                    selectinload(DecisionEdit.votes).joinedload(DecisionEditVote.user),
                ),
            )
            .order_by(Decision.id.desc())
        )
        return paginate_query(query, page, per_page)

    def open_with_early_close(self, now: datetime) -> list[Decision]:
        """The open decisions that close once every admin has voted, voted on at least once.

        Args:
            now: The current instant.

        Returns:
            The decisions, the oldest first, their votes loaded.
        """
        return (
            self.session.query(Decision)
            .options(selectinload(Decision.votes))
            .filter(
                Decision.closed_at.is_(None),
                Decision.ends_at > now,
                Decision.closes_early.is_(True),
                Decision.votes.any(),
            )
            .order_by(Decision.id)
            .all()
        )

    def count_unvoted(self, user_id: str, now: datetime) -> int:
        """How many open decisions an admin has not voted on yet.

        Args:
            user_id: The admin.
            now: The current instant.

        Returns:
            The number of decisions still open and without the admin's vote.
        """
        return (
            self.session.query(func.count(Decision.id))
            .filter(
                Decision.closed_at.is_(None),
                Decision.ends_at > now,
                ~Decision.votes.any(DecisionVote.user_id == user_id),
            )
            .scalar()
        )

    def due(self, now: datetime) -> list[Decision]:
        """The open decisions whose end has come, their rows locked until the commit.

        Args:
            now: The current instant.

        Returns:
            The decisions, the oldest first.
        """
        return (
            self.session.query(Decision)
            .filter(Decision.closed_at.is_(None), Decision.ends_at <= now)
            .order_by(Decision.id)
            .with_for_update()
            .populate_existing()
            .all()
        )
