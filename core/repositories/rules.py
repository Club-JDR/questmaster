"""Data access for the club's rules: the articles, their versions, their acceptances, the
channel's messages."""

from sqlalchemy import func

from core.models import RuleAcceptance, RuleArticle, RulesDiscordMessage, RuleVersion
from core.repositories.base import BaseRepository


class RuleArticleRepository(BaseRepository[RuleArticle]):
    """Data access for the articles being written (query-only, no commits)."""

    model_class = RuleArticle

    def get_document(self, document: str) -> list[RuleArticle]:
        """A document's articles.

        Args:
            document: Which rules.

        Returns:
            Its articles, in their order.
        """
        return (
            self.session.query(RuleArticle)
            .filter(RuleArticle.document == document)
            .order_by(RuleArticle.position, RuleArticle.id)
            .all()
        )

    def next_position(self, document: str) -> int:
        """The position after a document's last article.

        Args:
            document: Which rules.

        Returns:
            Its last position plus one (0 when it is empty).
        """
        last = (
            self.session.query(func.max(RuleArticle.position))
            .filter(RuleArticle.document == document)
            .scalar()
        )
        return 0 if last is None else last + 1


class RuleVersionRepository(BaseRepository[RuleVersion]):
    """Data access for the published versions (query-only, no commits)."""

    model_class = RuleVersion

    def get_latest(self, document: str) -> RuleVersion | None:
        """A document's version in force.

        Args:
            document: Which rules.

        Returns:
            Its last published version, or None if it never was.
        """
        return (
            self.session.query(RuleVersion)
            .filter(RuleVersion.document == document)
            .order_by(RuleVersion.number.desc())
            .first()
        )

    def last_asking_number(self, document: str) -> int | None:
        """The number of a document's last version that asks the members to accept it.

        Args:
            document: Which rules.

        Returns:
            Its number, or None if no version was published.
        """
        return (
            self.session.query(func.max(RuleVersion.number))
            .filter(RuleVersion.document == document, RuleVersion.asks_acceptance.is_(True))
            .scalar()
        )


class RuleAcceptanceRepository(BaseRepository[RuleAcceptance]):
    """Data access for the members' acceptances (query-only, no commits)."""

    model_class = RuleAcceptance

    def last_number(self, user_id: str, document: str) -> int | None:
        """The last version of a document a member accepted.

        Args:
            user_id: The member.
            document: Which rules.

        Returns:
            Its number, or None if they never accepted one.
        """
        return (
            self.session.query(func.max(RuleAcceptance.version_number))
            .filter(RuleAcceptance.user_id == user_id, RuleAcceptance.document == document)
            .scalar()
        )


class RulesDiscordMessageRepository(BaseRepository[RulesDiscordMessage]):
    """Data access for the rules channel's messages (query-only, no commits)."""

    model_class = RulesDiscordMessage

    def get_all_ordered(self) -> list[RulesDiscordMessage]:
        """The bot's messages in the rules channel.

        Returns:
            The rows, by position.
        """
        return self.session.query(RulesDiscordMessage).order_by(RulesDiscordMessage.position).all()
