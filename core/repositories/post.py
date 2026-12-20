"""Post repository for public site news articles."""

from datetime import datetime

from sqlalchemy.orm import load_only, selectinload

from config.constants import CONTENT_STATUS_PUBLISHED
from core.models import Post, User
from core.repositories.base import BaseRepository, Pagination, paginate_query
from core.repositories.list_filters import ContentFilters, filter_bounds


class PostRepository(BaseRepository[Post]):
    """Repository for Post entities."""

    model_class = Post
    search_columns = [Post.title, Post.slug]

    def base_query(self):
        """Return all posts, most recently published first (drafts last), authors loaded."""
        return (
            self.session.query(Post)
            .options(selectinload(Post.author))
            .order_by(Post.published_at.desc().nulls_last(), Post.id.desc())
        )

    def list_seo_fields(self) -> list[Post]:
        """List every post with only what the SEO checks compare, bodies left out.

        Returns:
            All posts: id, slug, titles and keyphrase.
        """
        return (
            self.session.query(Post)
            .options(
                load_only(Post.id, Post.slug, Post.title, Post.seo_title, Post.focus_keyphrase)
            )
            .all()
        )

    def paginate_filtered(
        self, page: int = 1, per_page: int = 25, filters: ContentFilters = ContentFilters()
    ) -> Pagination:
        """Return a page of posts (see :meth:`base_query`), filtered.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            filters: Text, status, author and SEO score (``in_menu`` is ignored).

        Returns:
            Pagination result for the requested page.
        """
        query = self.apply_search(self.base_query(), filters.search)
        if filters.status:
            query = query.filter(Post.status == filters.status)
        if filters.author:
            query = query.join(Post.author).filter(
                User.name.icontains(filters.author, autoescape=True)
            )
        query = filter_bounds(query, Post.seo_score, filters.seo)
        return paginate_query(query, page, per_page)

    def _published_query(self, now: datetime):
        """Posts visible to the public at ``now`` (published, date reached)."""
        return self.session.query(Post).filter(
            Post.status == CONTENT_STATUS_PUBLISHED,
            Post.published_at.isnot(None),
            Post.published_at <= now,
        )

    def list_published(self, now: datetime, limit: int | None = None) -> list[Post]:
        """List publicly visible posts, newest first.

        Args:
            now: Reference time; posts scheduled after it are excluded.
            limit: Maximum number of posts to return (all when None).

        Returns:
            Published posts ordered by publication date, newest first.
        """
        query = self._published_query(now).order_by(Post.published_at.desc(), Post.id.desc())
        if limit is not None:
            query = query.limit(limit)
        return query.all()

    def paginate_published(self, now: datetime, page: int, per_page: int) -> Pagination:
        """One page of the publicly visible posts, newest first.

        Args:
            now: Reference time; posts scheduled after it are excluded.
            page: Page number (1-based).
            per_page: Posts per page.

        Returns:
            Pagination of published posts.
        """
        query = self._published_query(now).order_by(Post.published_at.desc(), Post.id.desc())
        return paginate_query(query, page, per_page)

    def due_for_announcement(self, now: datetime) -> list[Post]:
        """The articles online to announce on Discord, their rows locked until the commit.

        Args:
            now: Reference time; posts scheduled after it are left out.

        Returns:
            The posts, the oldest first.
        """
        return (
            self._published_query(now)
            .filter(Post.announce.is_(True), Post.announced_at.is_(None))
            .order_by(Post.published_at, Post.id)
            .with_for_update()
            .populate_existing()
            .all()
        )

    def get_published_by_slug(self, slug: str, now: datetime) -> Post | None:
        """Find a publicly visible post by its slug.

        Args:
            slug: URL slug of the post.
            now: Reference time; a post scheduled after it is not visible.

        Returns:
            The post, or None if it does not exist or is not visible yet.
        """
        return self._published_query(now).filter(Post.slug == slug).first()

    def list_published_except(self, post_id: int, now: datetime, limit: int) -> list[Post]:
        """List other publicly visible posts, newest first ("À lire aussi").

        Args:
            post_id: ID of the post to exclude.
            now: Reference time; posts scheduled after it are excluded.
            limit: Maximum number of posts to return.

        Returns:
            Published posts other than ``post_id``, newest first.
        """
        return (
            self._published_query(now)
            .filter(Post.id != post_id)
            .order_by(Post.published_at.desc(), Post.id.desc())
            .limit(limit)
            .all()
        )

    def get_by_slug(self, slug: str) -> Post | None:
        """Find a post by slug, whatever its status.

        Args:
            slug: URL slug of the post.

        Returns:
            The post, or None.
        """
        return self.session.query(Post).filter(Post.slug == slug).first()
