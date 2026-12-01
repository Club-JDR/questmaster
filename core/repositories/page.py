"""Page repository for editable pages of the public site."""

from sqlalchemy.orm import aliased, load_only, selectinload

from config.constants import CONTENT_STATUS_PUBLISHED
from core.extensions import db
from core.models import Page
from core.repositories.base import BaseRepository, Pagination, paginate_query
from core.repositories.list_filters import ContentFilters, filter_bounds


class PageRepository(BaseRepository[Page]):
    """Repository for Page entities."""

    model_class = Page
    search_columns = [Page.title, Page.slug]

    def base_query(self):
        """Return all pages as a tree: each parent followed by its sub-pages.

        Pages are sorted by their top-level page's position and title, then
        parents before their children, then by position and title. The last
        editor and the sub-pages are loaded (the admin list shows both).
        """
        parent = aliased(Page)
        return (
            self.session.query(Page)
            .options(selectinload(Page.updated_by), selectinload(Page.children))
            .outerjoin(parent, Page.parent_id == parent.id)
            .order_by(
                db.func.coalesce(parent.position, Page.position),
                db.func.coalesce(parent.title, Page.title),
                Page.parent_id.isnot(None),
                Page.position,
                Page.title,
            )
        )

    def paginate_filtered(
        self, page: int = 1, per_page: int = 25, filters: ContentFilters = ContentFilters()
    ) -> Pagination:
        """Return a page of the pages tree (see :meth:`base_query`), filtered.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            filters: Text, status, menu and SEO score (``author`` is ignored).

        Returns:
            Pagination result for the requested page.
        """
        query = self.apply_search(self.base_query(), filters.search)
        if filters.status:
            query = query.filter(Page.status == filters.status)
        if filters.in_menu is not None:
            query = query.filter(Page.show_in_menu.is_(filters.in_menu))
        query = filter_bounds(query, Page.seo_score, filters.seo)
        return paginate_query(query, page, per_page)

    def _published_query(self):
        """Pages visible to the public."""
        return self.session.query(Page).filter(Page.status == CONTENT_STATUS_PUBLISHED)

    def get_by_slug(self, slug: str, parent_id: int | None = None) -> Page | None:
        """Find a page by slug among the children of a parent, whatever its status.

        Args:
            slug: URL slug of the page.
            parent_id: Parent page ID, or None for top-level pages.

        Returns:
            The page, or None.
        """
        return (
            self.session.query(Page)
            .filter(
                Page.slug == slug,
                Page.parent_id.is_(None) if parent_id is None else Page.parent_id == parent_id,
            )
            .first()
        )

    def get_published_by_path(self, slug: str, parent_slug: str | None = None) -> Page | None:
        """Find a published page by its URL segments.

        Args:
            slug: URL slug of the page.
            parent_slug: Slug of its parent page, or None for a top-level page.

        Returns:
            The page, or None if it does not exist or is a draft.
        """
        query = self._published_query().filter(Page.slug == slug)
        if parent_slug is None:
            return query.filter(Page.parent_id.is_(None)).first()
        parent = aliased(Page)
        return (
            query.join(parent, Page.parent_id == parent.id)
            .filter(parent.slug == parent_slug)
            .first()
        )

    def list_top_level(self, exclude_id: int | None = None) -> list[Page]:
        """List top-level pages (candidates to be a parent), in menu order.

        Args:
            exclude_id: Page to leave out (the page being edited).

        Returns:
            Pages without a parent.
        """
        query = self.session.query(Page).filter(Page.parent_id.is_(None))
        if exclude_id is not None:
            query = query.filter(Page.id != exclude_id)
        return query.order_by(Page.position, Page.title).all()

    def list_published_children(self, parent_id: int) -> list[Page]:
        """List the published sub-pages of a page, in menu order.

        Args:
            parent_id: Parent page ID.

        Returns:
            Published children ordered by position then title.
        """
        return (
            self._published_query()
            .filter(Page.parent_id == parent_id)
            .order_by(Page.position, Page.title)
            .all()
        )

    def list_published(self) -> list[Page]:
        """List published pages in menu order.

        Returns:
            Published pages ordered by position then title.
        """
        return self._published_query().order_by(Page.position, Page.title).all()

    def list_with_parents(self) -> list[Page]:
        """List every page, whatever its status, its parent loaded (for their paths).

        Returns:
            All pages.
        """
        return self.session.query(Page).options(selectinload(Page.parent)).all()

    def list_seo_fields(self) -> list[Page]:
        """List every page with only what the SEO checks compare, bodies left out.

        Returns:
            All pages: id, slug, parent (its slug, for the path), titles and keyphrase.
        """
        fields = (Page.id, Page.slug, Page.parent_id, Page.title, Page.seo_title)
        return (
            self.session.query(Page)
            .options(
                load_only(*fields, Page.focus_keyphrase),
                selectinload(Page.parent).load_only(Page.id, Page.slug),
            )
            .all()
        )

    def list_menu(self) -> list[Page]:
        """List published top-level pages shown in the site navigation.

        Returns:
            Published top-level pages flagged ``show_in_menu``, by position
            then title.
        """
        return (
            self._published_query()
            .filter(Page.show_in_menu.is_(True), Page.parent_id.is_(None))
            .order_by(Page.position, Page.title)
            .all()
        )
