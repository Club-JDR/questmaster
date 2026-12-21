"""Help centre repositories: the articles and their search, the unanswered searches, the FAQ's
Discord messages."""

from datetime import datetime

from sqlalchemy import func, literal_column

from config.constants import HELP_AUDIENCE_ADMIN, HELP_SOURCE_FAQ, HELP_SOURCE_GUIDE
from core.models import HelpArticle, HelpDiscordMessage, HelpUnansweredSearch
from core.repositories.base import BaseRepository

#: PostgreSQL's text search configuration: French stems, French stop words.
_CONFIG = literal_column("'french'::regconfig")
#: The weights: the title and wordings, then the rest.
_MAIN, _TEXT = literal_column("'A'::\"char\""), literal_column("'C'::\"char\"")


def _vector():
    """An article's searched text: the title and wordings weigh most (A), the rest less (C)."""
    main = func.setweight(func.to_tsvector(_CONFIG, HelpArticle.search_main), _MAIN)
    text = func.setweight(func.to_tsvector(_CONFIG, HelpArticle.search_text), _TEXT)
    return main.op("||")(text)


class HelpArticleRepository(BaseRepository[HelpArticle]):
    """Data access for the help centre's articles (query-only, no commits)."""

    model_class = HelpArticle

    def get_by_slug(self, slug: str) -> HelpArticle | None:
        """An article by its address.

        Args:
            slug: Its slug.

        Returns:
            The article, or None.
        """
        return self.session.query(HelpArticle).filter(HelpArticle.slug == slug).first()

    def get_by_slugs(self, slugs: list[str]) -> list[HelpArticle]:
        """Articles by their addresses.

        Args:
            slugs: Their slugs.

        Returns:
            Those that exist, in no given order.
        """
        if not slugs:
            return []
        return self.session.query(HelpArticle).filter(HelpArticle.slug.in_(slugs)).all()

    def get_all_ordered(
        self, published_only: bool = False, with_admin: bool = True
    ) -> list[HelpArticle]:
        """Every article, FAQ first, then by category and position.

        Args:
            published_only: Leave out the FAQ's drafts.
            with_admin: Keep the admins' guide.

        Returns:
            The articles.
        """
        query = self.session.query(HelpArticle)
        if published_only:
            query = query.filter(HelpArticle.published.is_(True))
        if not with_admin:
            query = query.filter(HelpArticle.audience != HELP_AUDIENCE_ADMIN)
        return query.order_by(
            HelpArticle.source, HelpArticle.position, HelpArticle.category, HelpArticle.id
        ).all()

    def get_guide(self) -> list[HelpArticle]:
        """The user guide's articles.

        Returns:
            The articles copied from the files.
        """
        return (
            self.session.query(HelpArticle).filter(HelpArticle.source == HELP_SOURCE_GUIDE).all()
        )

    def get_faq_for_discord(self) -> list[HelpArticle]:
        """The FAQ's articles shown in the Discord channel.

        Returns:
            The published ones marked so, in their order; never the admins'.
        """
        return (
            self.session.query(HelpArticle)
            .filter(
                HelpArticle.source == HELP_SOURCE_FAQ,
                HelpArticle.published.is_(True),
                HelpArticle.discord.is_(True),
                HelpArticle.audience != HELP_AUDIENCE_ADMIN,
            )
            .order_by(HelpArticle.position, HelpArticle.id)
            .all()
        )

    def get_featured(self, with_admin: bool = True) -> list[HelpArticle]:
        """The articles put forward when nothing is typed.

        Args:
            with_admin: Keep the admins' guide.

        Returns:
            The published ones marked so, FAQ first.
        """
        query = self.session.query(HelpArticle).filter(
            HelpArticle.featured.is_(True), HelpArticle.published.is_(True)
        )
        if not with_admin:
            query = query.filter(HelpArticle.audience != HELP_AUDIENCE_ADMIN)
        return query.order_by(HelpArticle.source, HelpArticle.position, HelpArticle.id).all()

    def next_position(self, source: str) -> int:
        """The position after a source's last article.

        Args:
            source: ``faq`` or ``guide``.

        Returns:
            One more than the highest, 0 for the first.
        """
        top = (
            self.session.query(func.max(HelpArticle.position))
            .filter(HelpArticle.source == source)
            .scalar()
        )
        return 0 if top is None else top + 1

    def search(
        self, query: str, limit: int, published_only: bool = True, with_admin: bool = True
    ) -> list[tuple[HelpArticle, float]]:
        """Articles matching a text search query, best first.

        Args:
            query: A ``to_tsquery`` expression of plain words (``mj | meneur:*``).
            limit: The most articles.
            published_only: Leave out the FAQ's drafts.
            with_admin: Keep the admins' guide.

        Returns:
            Each article with its rank.
        """
        tsquery = func.to_tsquery(_CONFIG, query)
        vector = _vector()
        rank = func.ts_rank(vector, tsquery).label("rank")
        rows = self.session.query(HelpArticle, rank).filter(vector.op("@@")(tsquery))
        if published_only:
            rows = rows.filter(HelpArticle.published.is_(True))
        if not with_admin:
            rows = rows.filter(HelpArticle.audience != HELP_AUDIENCE_ADMIN)
        rows = rows.order_by(rank.desc(), HelpArticle.source, HelpArticle.position)
        return [(article, float(score)) for article, score in rows.limit(limit).all()]


class HelpUnansweredSearchRepository(BaseRepository[HelpUnansweredSearch]):
    """Data access for the searches without an answer (query-only, no commits)."""

    model_class = HelpUnansweredSearch

    def get_by_query(self, query: str) -> HelpUnansweredSearch | None:
        """A question already asked.

        Args:
            query: It, without accents nor case.

        Returns:
            Its row, or None.
        """
        return (
            self.session.query(HelpUnansweredSearch)
            .filter(HelpUnansweredSearch.query == query)
            .first()
        )

    def get_most_asked(self, limit: int) -> list[HelpUnansweredSearch]:
        """The questions without an answer, most asked first.

        Args:
            limit: The most rows.

        Returns:
            The rows, most asked then latest first.
        """
        return (
            self.session.query(HelpUnansweredSearch)
            .order_by(HelpUnansweredSearch.count.desc(), HelpUnansweredSearch.last_at.desc())
            .limit(limit)
            .all()
        )

    def delete_older_than(self, cutoff: datetime) -> int:
        """Forget the questions not asked since a date.

        Args:
            cutoff: The date.

        Returns:
            How many were deleted.
        """
        return (
            self.session.query(HelpUnansweredSearch)
            .filter(HelpUnansweredSearch.last_at < cutoff)
            .delete(synchronize_session=False)
        )


class HelpDiscordMessageRepository(BaseRepository[HelpDiscordMessage]):
    """Data access for the FAQ channel's messages (query-only, no commits)."""

    model_class = HelpDiscordMessage

    def get_all_ordered(self) -> list[HelpDiscordMessage]:
        """The bot's messages in the FAQ channel.

        Returns:
            The rows, by position.
        """
        return self.session.query(HelpDiscordMessage).order_by(HelpDiscordMessage.position).all()
