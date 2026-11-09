"""Redirect repository for public site URL redirections."""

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
