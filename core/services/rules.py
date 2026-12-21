"""The club's rules: two documents of numbered articles, written as a draft, published as versions.

The admins edit the articles (the draft); publishing takes a snapshot of them, the next version
of the document, which the public page, the Discord channel and the help centre's search show. An article keeps its id
across versions, so that a sanction or an acceptance can point to it: an infraction keeps the version
too, to show the article as it then read.

Members accept the general rules before registering to a game, and GMs the GMs' before publishing an
announcement. An acceptance covers the later versions until one asks again (the admins choose when
publishing; the first version always asks).

Under each article, its sanctions table: the ways of breaching it, each with its successive
sanctions. A breach keeps its id across versions, so that an infraction can name it.
"""

import logging
import secrets
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError

from config.constants import (
    RULE_BODY_MAX_LENGTH,
    RULE_BREACH_ID_LENGTH,
    RULE_BREACH_LABEL_MAX_LENGTH,
    RULE_BREACHES_MAX,
    RULE_EMOJI_MAX_LENGTH,
    RULE_SANCTION_DETAIL_MAX_LENGTH,
    RULE_SANCTION_STEPS_MAX,
    RULE_SUMMARY_MAX_LENGTH,
    RULE_TITLE_MAX_LENGTH,
    RULES_DOCUMENTS,
    RULES_MAX_ARTICLES,
    SANCTION_LEVELS,
)
from core.exceptions import NotFoundError, ValidationError
from core.extensions import db
from core.models import RuleAcceptance, RuleArticle, RuleVersion
from core.repositories.rules import (
    RuleAcceptanceRepository,
    RuleArticleRepository,
    RuleVersionRepository,
)
from core.services.help_rules import index_rules
from core.services.rules_discord import SYNC_RULES_TASK
from core.services.showcase import ShowcaseService
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)

#: An article's fields and their limits; the title and the full text are required.
_FIELDS = {
    "emoji": (RULE_EMOJI_MAX_LENGTH, False),
    "title": (RULE_TITLE_MAX_LENGTH, True),
    "summary": (RULE_SUMMARY_MAX_LENGTH, False),
    "body_md": (RULE_BODY_MAX_LENGTH, True),
}


@dataclass(frozen=True)
class RulesDraft:
    """A document as its admins see it.

    Attributes:
        document: Which rules.
        articles: The draft's articles, in order.
        version: The version in force, or None if it was never published.
        changes: How many articles differ from it (moved, changed, added or removed).
    """

    document: str
    articles: list[RuleArticle]
    version: RuleVersion | None
    changes: int


@dataclass(frozen=True)
class PublishedArticle:
    """An article of a version in force.

    Attributes:
        document: Which rules.
        number: Its rank in the version, from 1.
        article: Its snapshot.
        version_id: The version that holds it.
    """

    document: str
    number: int
    article: dict
    version_id: int


def find_article(version: RuleVersion | None, article_id: int | None) -> PublishedArticle | None:
    """An article as a version has it, with its number there.

    Args:
        version: The version, or None.
        article_id: The article, or None.

    Returns:
        The article, or None if the version does not hold it.
    """
    for rank, article in enumerate(version.articles if version else [], start=1):
        if article["id"] == article_id:
            return PublishedArticle(version.document, rank, article, version.id)
    return None


def find_breach(article: dict, breach_id: str | None) -> dict | None:
    """A breach of an article's sanctions table.

    Args:
        article: The article's snapshot (a version older than the table has none).
        breach_id: The breach, or None.

    Returns:
        The breach, or None if the article has no such breach.
    """
    return next((b for b in article.get("breaches", []) if b["id"] == breach_id), None)


def _invalid_breach(index: int) -> ValidationError:
    return ValidationError("Invalid breach.", field="breaches", details={"index": index})


def _clean_steps(steps: object, index: int) -> list[dict]:
    """A breach's successive sanctions, checked."""
    if not isinstance(steps, list) or not 1 <= len(steps) <= RULE_SANCTION_STEPS_MAX:
        raise _invalid_breach(index)
    clean = []
    for step in steps:
        level = step.get("level") if isinstance(step, dict) else None
        detail = (step.get("detail") or "").strip() if level else ""
        if level not in SANCTION_LEVELS or len(detail) > RULE_SANCTION_DETAIL_MAX_LENGTH:
            raise _invalid_breach(index)
        clean.append({"level": level, "detail": detail})
    return clean


def clean_breaches(raw: object, kept: set[str]) -> list[dict]:
    """An article's sanctions table as the admins send it, checked; a new breach gets an id.

    Args:
        raw: The breaches, in order: ``label``, ``steps`` and, for one already there, ``id``.
        kept: The ids the article's breaches already have (another id is replaced).

    Returns:
        The breaches, trimmed.

    Raises:
        ValidationError: If there are too many breaches, or one has no label, too long a label,
            no sanction or too many, or a sanction unknown (``details.index`` says which).
    """
    if not isinstance(raw, list) or len(raw) > RULE_BREACHES_MAX:
        raise ValidationError(
            "Too many breaches.", field="breaches", details={"limit": RULE_BREACHES_MAX}
        )
    breaches, used = [], set()
    for index, item in enumerate(raw):
        item = item if isinstance(item, dict) else {}
        label = (item.get("label") or "").strip()
        if not label or len(label) > RULE_BREACH_LABEL_MAX_LENGTH:
            raise _invalid_breach(index)
        breach_id = item.get("id")
        if breach_id not in kept or breach_id in used:
            breach_id = secrets.token_hex(RULE_BREACH_ID_LENGTH // 2)
        used.add(breach_id)
        breaches.append(
            {"id": breach_id, "label": label, "steps": _clean_steps(item.get("steps"), index)}
        )
    return breaches


def _changes(articles: list[RuleArticle], version: RuleVersion | None) -> int:
    """How many articles a publication would change, a moved one included."""
    draft = [a.snapshot() for a in articles]
    published = version.articles if version else []
    kept = {a["id"] for a in draft}
    changed = sum(
        1 for rank, a in enumerate(draft) if rank >= len(published) or published[rank] != a
    )
    return changed + sum(1 for a in published if a["id"] not in kept)


class RulesService:
    """Write the rules, publish them, read the versions in force."""

    def __init__(self, repository=None, versions=None, outbox=None):
        self.repo = repository or RuleArticleRepository()
        self.versions = versions or RuleVersionRepository()
        self.acceptances = RuleAcceptanceRepository()
        self._outbox = outbox

    @property
    def outbox(self):
        """The Discord outbox (created on first use)."""
        if self._outbox is None:
            from core.services.discord_outbox import DiscordOutboxService

            self._outbox = DiscordOutboxService()
        return self._outbox

    @staticmethod
    def _check_document(document: str) -> str:
        if document not in RULES_DOCUMENTS:
            raise NotFoundError("Unknown rules.", resource_type="RuleVersion")
        return document

    # -- Reading ----------------------------------------------------------------

    def published(self, document: str) -> RuleVersion:
        """A document's version in force, for anyone.

        Args:
            document: Which rules.

        Returns:
            Its last version.

        Raises:
            NotFoundError: If the document is unknown or was never published.
        """
        version = self.versions.get_latest(self._check_document(document))
        if version is None:
            raise NotFoundError("These rules are not published.", resource_type="RuleVersion")
        return version

    def published_all(self) -> list[RuleVersion]:
        """The documents' versions in force, those never published left out.

        Returns:
            One version per published document, in the documents' order.
        """
        versions = (self.versions.get_latest(document) for document in RULES_DOCUMENTS)
        return [version for version in versions if version is not None]

    def published_article(self, article_id: int) -> PublishedArticle | None:
        """An article as the version in force has it, for « Détail » on Discord.

        Args:
            article_id: The article.

        Returns:
            Its document, number and snapshot, or None if no version in force holds it.
        """
        for version in self.published_all():
            found = find_article(version, article_id)
            if found is not None:
                return found
        return None

    def published_articles(self) -> list[PublishedArticle]:
        """Every article in force, the general rules first, for choosing the one breached.

        Returns:
            The articles of each published document, in order.
        """
        return [
            PublishedArticle(version.document, rank, article, version.id)
            for version in self.published_all()
            for rank, article in enumerate(version.articles, start=1)
        ]

    # -- Acceptance -------------------------------------------------------------------

    def has_accepted(self, user_id: str, document: str) -> bool:
        """Whether a member accepted a document as far as it asks.

        Args:
            user_id: The member.
            document: Which rules.

        Returns:
            True once they accepted its last version asking for it, or when it was never published.
        """
        asking = self.versions.last_asking_number(document)
        if asking is None:
            return True
        accepted = self.acceptances.last_number(user_id, document)
        return accepted is not None and accepted >= asking

    def to_accept(self, user_id: str) -> list[str]:
        """The documents a member has still to accept.

        Args:
            user_id: The member.

        Returns:
            The documents, in their order.
        """
        return [d for d in RULES_DOCUMENTS if not self.has_accepted(user_id, d)]

    def accept(self, user_id: str, document: str) -> tuple[RuleVersion, bool]:
        """Record that a member accepts a document's version in force.

        Args:
            user_id: The member (their account exists).
            document: Which rules.

        A second acceptance racing the first (a double click) finds the version already accepted.

        Returns:
            The version, and whether this was new (False when it was already accepted).

        Raises:
            NotFoundError: If the document is unknown or was never published.
        """
        version = self.published(document)
        accepted = self.acceptances.last_number(user_id, document)
        if accepted is not None and accepted >= version.number:
            return version, False
        try:
            self.acceptances.add(
                RuleAcceptance(
                    user_id=user_id,
                    document=document,
                    version_number=version.number,
                    accepted_at=now_utc(),
                )
            )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return version, False
        logger.info(f"Version {version.number} of the {document} rules accepted by a member")
        return version, True

    def draft(self, document: str) -> RulesDraft:
        """A document's draft, its version in force and what publishing would change.

        Args:
            document: Which rules.

        Returns:
            The draft.

        Raises:
            NotFoundError: If the document is unknown.
        """
        articles = self.repo.get_document(self._check_document(document))
        version = self.versions.get_latest(document)
        return RulesDraft(document, articles, version, _changes(articles, version))

    def get(self, article_id: int) -> RuleArticle:
        """An article of the draft.

        Args:
            article_id: The article.

        Returns:
            The article.

        Raises:
            NotFoundError: If it does not exist.
        """
        article = self.repo.get_by_id(article_id)
        if article is None:
            raise NotFoundError("Rule article not found.", resource_type="RuleArticle")
        return article

    # -- Writing the draft --------------------------------------------------------

    @staticmethod
    def _values(data: dict) -> dict:
        """An article's fields, trimmed and checked."""
        values = {}
        for field, (limit, required) in _FIELDS.items():
            value = (data.get(field) or "").strip()
            if (required and not value) or len(value) > limit:
                raise ValidationError(f"Invalid {field}.", field=field, details={"limit": limit})
            values[field] = value
        return values

    def create(self, document: str, data: dict) -> RuleArticle:
        """Add an article at the end of a document's draft.

        Args:
            document: Which rules.
            data: Its ``emoji``, ``title``, ``summary``, ``body_md`` and ``breaches``.

        Returns:
            The article.

        Raises:
            NotFoundError: If the document is unknown.
            ValidationError: If a field is refused, or the document is full (``RULES_FULL``).
        """
        articles = self.repo.get_document(self._check_document(document))
        if len(articles) >= RULES_MAX_ARTICLES:
            raise ValidationError(
                "Too many articles.", code="RULES_FULL", details={"count": RULES_MAX_ARTICLES}
            )
        article = RuleArticle(
            document=document,
            position=self.repo.next_position(document),
            updated_at=now_utc(),
            breaches=clean_breaches(data.get("breaches") or [], set()),
            **self._values(data),
        )
        self.repo.add(article)
        db.session.commit()
        logger.info(f"Rule article {article.id} added to the {document} rules")
        return article

    def update(self, article_id: int, data: dict) -> RuleArticle:
        """Change an article of the draft (seen once published).

        Args:
            article_id: The article.
            data: The fields that change, checked whole with what it holds (``breaches``
                replaced whole when given).

        Returns:
            The article.

        Raises:
            NotFoundError: If it does not exist.
            ValidationError: If a field is refused.
        """
        article = self.get(article_id)
        merged = {field: getattr(article, field) for field in _FIELDS} | data
        for field, value in self._values(merged).items():
            setattr(article, field, value)
        if "breaches" in data:
            kept = {breach["id"] for breach in article.breaches}
            article.breaches = clean_breaches(data["breaches"], kept)
        article.updated_at = now_utc()
        db.session.commit()
        logger.info(f"Rule article {article.id} changed")
        return article

    def delete(self, article_id: int) -> None:
        """Remove an article from the draft (it stays in the versions published).

        Args:
            article_id: The article.

        Raises:
            NotFoundError: If it does not exist.
        """
        self.repo.delete(self.get(article_id))
        db.session.commit()
        logger.info(f"Rule article {article_id} deleted")

    def reorder(self, document: str, ids: list[int]) -> RulesDraft:
        """Put a document's articles in a new order (their numbers follow it).

        Args:
            document: Which rules.
            ids: Every article's id, once each.

        Returns:
            The draft, in the new order.

        Raises:
            NotFoundError: If the document is unknown.
            ValidationError: If the ids are not exactly the document's.
        """
        articles = {a.id: a for a in self.repo.get_document(self._check_document(document))}
        if sorted(ids) != sorted(articles):
            raise ValidationError("Every article, once each.", field="ids")
        for position, article_id in enumerate(ids):
            articles[article_id].position = position
        db.session.commit()
        return self.draft(document)

    # -- Publishing -----------------------------------------------------------------

    def publish(
        self, document: str, admin_id: str | None, ask_acceptance: bool = False
    ) -> RulesDraft:
        """Publish the draft as the document's next version; the channel and the public site follow.

        Args:
            document: Which rules.
            admin_id: Who publishes.
            ask_acceptance: Whether the members accept it again (the first version always asks).

        Returns:
            The draft, now the version in force.

        Raises:
            NotFoundError: If the document is unknown.
            ValidationError: If the draft is empty (``RULES_EMPTY``) or the same as the
                version in force (``RULES_UNCHANGED``).
        """
        draft = self.draft(document)
        if not draft.articles:
            raise ValidationError("The rules have no article.", code="RULES_EMPTY")
        if not draft.changes:
            raise ValidationError(
                "Nothing changed since the last version.", code="RULES_UNCHANGED"
            )
        number = draft.version.number + 1 if draft.version else 1
        version = RuleVersion(
            document=document,
            number=number,
            articles=[a.snapshot() for a in draft.articles],
            published_at=now_utc(),
            published_by_id=admin_id,
            asks_acceptance=ask_acceptance or number == 1,
        )
        self.versions.add(version)
        index_rules(version)
        self.outbox.enqueue(SYNC_RULES_TASK, {})
        db.session.commit()
        ShowcaseService.purge_site_pages()  # the public site shows the rules too
        logger.info(f"Version {number} of the {document} rules published")
        return self.draft(document)
