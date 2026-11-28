"""Redirect repository for public site URL redirections."""

from datetime import datetime

from sqlalchemy import func

from core.models import Redirect
from core.repositories.base import BaseRepository


class RedirectRepository(BaseRepository[Redirect]):
    """Repository for Redirect entities."""

    model_class = Redirect
    search_columns = [Redirect.source_path, Redirect.target_url]

    def base_query(self):
        """Return all redirections, most recent first."""
        return self.session.query(Redirect).order_by(
            Redirect.created_at.desc(), Redirect.id.desc()
        )

    def get_by_source(self, source_path: str) -> Redirect | None:
        """Find the redirection for a source path.

        Args:
            source_path: Requested path, starting with ``/``.

        Returns:
            The redirection, or None.
        """
        return self.session.query(Redirect).filter(Redirect.source_path == source_path).first()

    def list_targeting(self, target_url: str) -> list[Redirect]:
        """List redirections pointing to a target.

        Args:
            target_url: Destination path or URL.

        Returns:
            Redirections whose target is ``target_url``.
        """
        return self.session.query(Redirect).filter(Redirect.target_url == target_url).all()

    def add_hits(self, source_path: str, count: int, last_hit_at: datetime) -> int:
        """Add servings to a redirection's counter (no commit).

        Args:
            source_path: The redirection's source path.
            count: Servings to add.
            last_hit_at: Time of the latest of them (kept if later than the stored one).

        Returns:
            Number of rows updated (0 when the redirection is gone).
        """
        return (
            self.session.query(Redirect)
            .filter(Redirect.source_path == source_path)
            .update(
                {
                    Redirect.hits: Redirect.hits + count,
                    Redirect.last_hit_at: func.greatest(
                        func.coalesce(Redirect.last_hit_at, last_hit_at), last_hit_at
                    ),
                },
                synchronize_session=False,
            )
        )
