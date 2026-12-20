"""PostTemplate repository: what the news articles start from."""

from core.models import PostTemplate
from core.repositories.base import BaseRepository


class PostTemplateRepository(BaseRepository[PostTemplate]):
    """Data access for the articles' templates (query-only, no commits)."""

    model_class = PostTemplate

    def get_all_ordered(self) -> list[PostTemplate]:
        """Every template.

        Returns:
            The templates, by name.
        """
        return self.session.query(PostTemplate).order_by(PostTemplate.name).all()

    def get_monthly(self) -> PostTemplate | None:
        """The template of the monthly news.

        Returns:
            The template, or None.
        """
        return (
            self.session.query(PostTemplate)
            .filter(PostTemplate.monthly.is_(True))
            .order_by(PostTemplate.id)
            .first()
        )
