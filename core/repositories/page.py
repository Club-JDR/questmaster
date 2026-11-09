"""Page repository for editable pages of the public site."""

from config.constants import CONTENT_STATUS_PUBLISHED
from core.models import Page
from core.repositories.base import BaseRepository


class PageRepository(BaseRepository[Page]):
    """Repository for Page entities."""

    model_class = Page
    search_columns = [Page.title, Page.slug]

    def base_query(self):
        """Return all pages in menu order, then alphabetically."""
        return self.session.query(Page).order_by(Page.position, Page.title)

    def _published_query(self):
        """Pages visible to the public."""
        return self.session.query(Page).filter(Page.status == CONTENT_STATUS_PUBLISHED)

    def get_by_slug(self, slug: str) -> Page | None:
        """Find a page by slug, whatever its status.

        Args:
            slug: URL slug of the page.

        Returns:
            The page, or None.
        """
        return self.session.query(Page).filter(Page.slug == slug).first()

    def get_published_by_slug(self, slug: str) -> Page | None:
        """Find a published page by slug.

        Args:
            slug: URL slug of the page.

        Returns:
            The page, or None if it does not exist or is a draft.
        """
        return self._published_query().filter(Page.slug == slug).first()

    def list_published(self) -> list[Page]:
        """List published pages in menu order.

        Returns:
            Published pages ordered by position then title.
        """
        return self._published_query().order_by(Page.position, Page.title).all()

    def list_menu(self) -> list[Page]:
        """List published pages shown in the site navigation.

        Returns:
            Published pages flagged ``show_in_menu``, by position then title.
        """
        return (
            self._published_query()
            .filter(Page.show_in_menu.is_(True))
            .order_by(Page.position, Page.title)
            .all()
        )
