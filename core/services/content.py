"""Content service: public site pages and news articles (read side)."""

from core.exceptions import NotFoundError
from core.models import Post
from core.repositories.post import PostRepository
from core.utils.timezone import now_utc


class ContentService:
    """Business logic for the public site's editorial content.

    Only the public read side exists so far; the admin write side (create,
    publish, SEO analysis) comes with the QuestMaster admin sections.
    """

    def __init__(self, post_repository: PostRepository | None = None):
        self.posts = post_repository or PostRepository()

    def list_recent_posts(self, limit: int = 3) -> list[Post]:
        """Return the latest publicly visible posts.

        Args:
            limit: Maximum number of posts to return.

        Returns:
            Published posts whose publication date is reached, newest first.
        """
        return self.posts.list_published(now_utc(), limit=limit)

    def list_published_posts(self) -> list[Post]:
        """Return every publicly visible post, newest first.

        Returns:
            All published posts whose publication date is reached.
        """
        return self.posts.list_published(now_utc())

    def get_published_post(self, slug: str) -> Post:
        """Return a publicly visible post by slug.

        Args:
            slug: URL slug of the post.

        Returns:
            The published post.

        Raises:
            NotFoundError: If no visible post has this slug (unknown, draft or
                scheduled in the future).
        """
        post = self.posts.get_published_by_slug(slug, now_utc())
        if post is None:
            raise NotFoundError(f"Post '{slug}' not found", resource_type="post", resource_id=slug)
        return post

    def list_related_posts(self, post: Post, limit: int = 2) -> list[Post]:
        """Return other recent posts to suggest after an article.

        Args:
            post: The post being read (excluded from the result).
            limit: Maximum number of posts to return.

        Returns:
            Other published posts, newest first.
        """
        return self.posts.list_published_except(post.id, now_utc(), limit)
