"""Post repository for public site news articles."""

from datetime import datetime

from sqlalchemy.orm import selectinload

from config.constants import CONTENT_STATUS_PUBLISHED
from core.models import Post
from core.repositories.base import BaseRepository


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
