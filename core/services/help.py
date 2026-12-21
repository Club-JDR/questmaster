"""The help centre: the club's FAQ and the user guide, read on /aide/, searched everywhere.

The FAQ is written by the admins here; the guide is copied from its files at each deploy
(``HelpGuideService``), its texts read-only. The search settings (other wordings, the club's
synonyms, the articles put forward) are the admins', for both. One search serves /aide/, the
header's quick search and ``/aide`` on Discord: PostgreSQL's French full text on texts without
accents, any word matching, the title and wordings weighing most.
"""

import logging
import re
from collections.abc import Collection
from dataclasses import dataclass
from datetime import timedelta

from slugify import slugify
from sqlalchemy.exc import IntegrityError

from config.constants import (
    HELP_AUDIENCES,
    HELP_BODY_MAX_LENGTH,
    HELP_CATEGORY_MAX_LENGTH,
    HELP_LINK_MAX_LENGTH,
    HELP_MAX_RELATED,
    HELP_MAX_WORDINGS,
    HELP_RESERVED_SLUGS,
    HELP_SEARCH_LIMIT,
    HELP_SEARCH_MAX_LENGTH,
    HELP_SEARCH_MAX_WORDS,
    HELP_SEARCH_MIN_LENGTH,
    HELP_SLUG_MAX_LENGTH,
    HELP_SOURCE_FAQ,
    HELP_SUMMARY_MAX_LENGTH,
    HELP_SYNONYMS_MAX_LENGTH,
    HELP_TITLE_MAX_LENGTH,
    HELP_UNANSWERED_RETENTION_DAYS,
    HELP_WORDING_MAX_LENGTH,
)
from core.exceptions import NotFoundError, RateLimitedError, ValidationError
from core.extensions import db
from core.models import HelpArticle, HelpUnansweredSearch
from core.repositories.help import HelpArticleRepository, HelpUnansweredSearchRepository
from core.repositories.setting import SettingRepository
from core.services.help_discord import SYNC_HELP_FAQ_TASK
from core.services.rate_limit import (
    HELP_FEEDBACK_LIMIT,
    HELP_UNANSWERED_LIMIT,
    RateLimitService,
)
from core.utils.help_text import parse_synonyms, question_words, search_text
from core.utils.logger import sanitize_log_value
from core.utils.timezone import now_utc
from core.utils.todo_detection import normalize

logger = logging.getLogger(__name__)

#: The club's synonyms, one group per line, in the settings' table.
HELP_SYNONYMS_KEY = "help_synonyms"
#: A path of QuestMaster: one slash, not two (another site's).
_PATH = re.compile(r"/(?![/\\])[^\s<>\"]*")
#: Words shorter than this are matched whole, longer ones as a word's start too.
_PREFIX_FROM = 4
#: Fields an admin may change on a guide or rules article: its texts come from their source.
_GUIDE_FIELDS = frozenset({"extra_wordings", "featured"})
_UNANSWERED_SHOWN = 100


@dataclass(frozen=True)
class HelpHit:
    """An article a search found.

    Attributes:
        article: The article.
        rank: How well it matches (higher is better).
    """

    article: HelpArticle
    rank: float


def article_search_texts(article: HelpArticle) -> None:
    """Fill what the search reads of an article from its texts.

    Args:
        article: The article, changed in place.
    """
    article.search_main = search_text(
        article.title, *(article.wordings or []), *(article.extra_wordings or [])
    )
    article.search_text = search_text(article.summary, article.body_md, article.category)


def clean_wordings(values: Collection[str] | None, field: str) -> list[str]:
    """Other wordings trimmed, each once; refused when too many or too long.

    Args:
        values: The wordings typed.
        field: Which field, for the refusal.

    Returns:
        The wordings kept, in their order.

    Raises:
        ValidationError: If there are too many, or one is too long.
    """
    kept: dict[str, str] = {}
    for value in values or ():
        if value and value.strip():
            kept.setdefault(normalize(value), value.strip())
    cleaned = list(kept.values())
    if len(cleaned) > HELP_MAX_WORDINGS or any(len(v) > HELP_WORDING_MAX_LENGTH for v in cleaned):
        raise ValidationError(
            "Too many wordings, or one too long.",
            field=field,
            details={"count": HELP_MAX_WORDINGS, "limit": HELP_WORDING_MAX_LENGTH},
        )
    return cleaned


def check_link_path(value: str | None, field: str = "link_path") -> str | None:
    """A QuestMaster path, or None.

    Args:
        value: What was typed.
        field: Which field, for the refusal.

    Returns:
        The path trimmed, or None when empty.

    Raises:
        ValidationError: If it is not a path of this site.
    """
    value = (value or "").strip()
    if not value:
        return None
    if len(value) > HELP_LINK_MAX_LENGTH or not _PATH.fullmatch(value):
        raise ValidationError("The link must be a path of QuestMaster.", field=field)
    return value


def _text(data: dict, field: str, limit: int, *, required: bool) -> str:
    value = (data.get(field) or "").strip()
    if (required and not value) or len(value) > limit:
        raise ValidationError(f"Invalid {field}.", field=field, details={"limit": limit})
    return value


def tsquery(question: str, synonyms: list[list[str]]) -> str | None:
    """The text search query of a question: any of its words, and their synonyms.

    Args:
        question: What was typed.
        synonyms: The club's groups of synonyms (``parse_synonyms``).

    Returns:
        A ``to_tsquery`` expression of plain words, or None when the question has none.
    """
    words = question_words(question, HELP_SEARCH_MAX_WORDS)
    plain = f" {' '.join(words)} "
    terms = list(words)
    for group in synonyms:
        if any(f" {word} " in plain for word in group):
            terms.extend(group)
    parts = []
    for term in dict.fromkeys(terms):
        pieces = term.split()
        if len(pieces) > 1:
            parts.append("(" + " <-> ".join(pieces) + ")")
        else:
            parts.append(f"{term}:*" if len(term) >= _PREFIX_FROM else term)
    return " | ".join(parts) or None


class HelpService:
    """Read, search and keep the help centre's articles."""

    def __init__(
        self,
        repository=None,
        unanswered_repository=None,
        settings_repository=None,
        rate_limits=None,
        outbox=None,
    ):
        self.repo = repository or HelpArticleRepository()
        self.unanswered = unanswered_repository or HelpUnansweredSearchRepository()
        self.settings = settings_repository or SettingRepository()
        self.rate_limits = rate_limits or RateLimitService()
        self._outbox = outbox

    @property
    def outbox(self):
        """The Discord outbox (created on first use)."""
        if self._outbox is None:
            from core.services.discord_outbox import DiscordOutboxService

            self._outbox = DiscordOutboxService()
        return self._outbox

    # -- Reading ----------------------------------------------------------------

    def list_published(self) -> list[HelpArticle]:
        """What members read on /aide/.

        Returns:
            The published articles, FAQ first, by position.
        """
        return self.repo.get_all_ordered(published_only=True)

    def featured(self) -> list[HelpArticle]:
        """The articles put forward when nothing is typed.

        Returns:
            The published ones the admins marked.
        """
        return self.repo.get_featured()

    def get_published(self, slug: str) -> HelpArticle:
        """A published article, by its address.

        Args:
            slug: Its slug.

        Returns:
            The article.

        Raises:
            NotFoundError: If there is none, or it is a draft.
        """
        article = self.repo.get_by_slug(slug)
        if article is None or not article.published:
            raise NotFoundError("Help article not found.", resource_type="HelpArticle")
        return article

    def related(self, article: HelpArticle) -> list[HelpArticle]:
        """An article's related articles members may read.

        Args:
            article: The article.

        Returns:
            The published ones, in the article's order.
        """
        found = {a.slug: a for a in self.repo.get_by_slugs(article.related or [])}
        return [found[s] for s in article.related or [] if s in found and found[s].published]

    # -- Search -----------------------------------------------------------------

    def synonyms_text(self) -> str:
        """The club's synonyms, as the admins wrote them.

        Returns:
            One group per line, commas between (empty when none).
        """
        row = self.settings.get_by_key(HELP_SYNONYMS_KEY)
        return (row.value or "") if row else ""

    def search(
        self, question: str, *, limit: int = HELP_SEARCH_LIMIT, published_only: bool = True
    ) -> list[HelpHit]:
        """The articles answering a question, best first.

        Args:
            question: What was typed (shorter than ``HELP_SEARCH_MIN_LENGTH``: nothing).
            limit: The most articles.
            published_only: Leave out the FAQ's drafts (the admins' try box keeps them).

        Returns:
            The articles found.
        """
        question = (question or "").strip()[:HELP_SEARCH_MAX_LENGTH]
        if len(question) < HELP_SEARCH_MIN_LENGTH:
            return []
        query = tsquery(question, parse_synonyms(self.synonyms_text()))
        if not query:
            return []
        rows = self.repo.search(query, limit, published_only=published_only)
        return [HelpHit(article, rank) for article, rank in rows]

    def record_unanswered(
        self, question: str, address: str | None = None, user_id: str | None = None
    ) -> None:
        """Keep a question the search found nothing for, without who asked it.

        Best effort: someone asking too often is not recorded.

        Args:
            question: What was typed.
            address: The client's address, for the limit.
            user_id: Or the Discord member's id (``/aide``), for the limit: never kept.
        """
        question = (question or "").strip()[:HELP_SEARCH_MAX_LENGTH]
        key = " ".join(question_words(question, HELP_SEARCH_MAX_WORDS))
        if len(key) <= HELP_SEARCH_MIN_LENGTH:
            return
        try:
            if user_id:
                self.rate_limits.hit(HELP_UNANSWERED_LIMIT, f"user:{user_id}")
            else:
                self.rate_limits.hit_from_address(HELP_UNANSWERED_LIMIT, address)
        except RateLimitedError:
            return
        now = now_utc()
        row = self.unanswered.get_by_query(key)
        if row is None:
            self.unanswered.add(HelpUnansweredSearch(query=key, example=question, last_at=now))
        else:
            row.count, row.example, row.last_at = row.count + 1, question, now
        self.unanswered.delete_older_than(now - timedelta(days=HELP_UNANSWERED_RETENTION_DAYS))
        try:
            db.session.commit()
        except IntegrityError:  # the same question, at the same time, from elsewhere
            db.session.rollback()

    def give_feedback(self, slug: str, helpful: bool, address: str | None) -> HelpArticle:
        """Count an answer to « Cette réponse vous a-t-elle aidé ? ».

        Args:
            slug: The article.
            helpful: « Oui » or « Non ».
            address: The client's address, for the limit.

        Returns:
            The article.

        Raises:
            NotFoundError: If there is no such published article.
            RateLimitedError: If the client answered too often.
        """
        article = self.get_published(slug)
        self.rate_limits.hit_from_address(HELP_FEEDBACK_LIMIT, address)
        column = HelpArticle.helpful if helpful else HelpArticle.unhelpful
        self.repo.session.query(HelpArticle).filter(HelpArticle.id == article.id).update(
            {column: column + 1}, synchronize_session=False
        )
        db.session.commit()
        return article

    # -- The admin section ------------------------------------------------------

    def list_all(self) -> list[HelpArticle]:
        """Every article, drafts included.

        Returns:
            The articles, FAQ first, by position.
        """
        return self.repo.get_all_ordered()

    def get(self, article_id: int) -> HelpArticle:
        """An article.

        Args:
            article_id: The article.

        Returns:
            The article.

        Raises:
            NotFoundError: If it does not exist.
        """
        article = self.repo.get_by_id(article_id)
        if article is None:
            raise NotFoundError("Help article not found.", resource_type="HelpArticle")
        return article

    def _slug(self, data: dict, title: str, article_id: int | None) -> str:
        raw = (data.get("slug") or "").strip() or title
        slug = slugify(raw, max_length=HELP_SLUG_MAX_LENGTH, word_boundary=True)
        other = self.repo.get_by_slug(slug) if slug else None
        if not slug or slug in HELP_RESERVED_SLUGS or (other and other.id != article_id):
            raise ValidationError("This address is taken.", field="slug", code="SLUG_TAKEN")
        return slug

    def _related(self, values: Collection[str] | None, slug: str) -> list[str]:
        slugs = list(dict.fromkeys(s.strip() for s in values or () if s and s.strip()))
        slugs = [s for s in slugs if s != slug]
        known = {a.slug for a in self.repo.get_by_slugs(slugs)}
        if len(slugs) > HELP_MAX_RELATED or any(s not in known for s in slugs):
            raise ValidationError(
                "Unknown or too many related articles.",
                field="related",
                details={"count": HELP_MAX_RELATED},
            )
        return slugs

    def _faq_values(self, data: dict, article_id: int | None) -> dict:
        """An FAQ article's fields, checked."""
        title = _text(data, "title", HELP_TITLE_MAX_LENGTH, required=True)
        slug = self._slug(data, title, article_id)
        audience = data.get("audience") or HELP_AUDIENCES[0]
        if audience not in HELP_AUDIENCES:
            raise ValidationError("Unknown audience.", field="audience")
        return {
            "title": title,
            "slug": slug,
            "summary": _text(data, "summary", HELP_SUMMARY_MAX_LENGTH, required=True),
            "body_md": _text(data, "body_md", HELP_BODY_MAX_LENGTH, required=False),
            "category": _text(data, "category", HELP_CATEGORY_MAX_LENGTH, required=True),
            "audience": audience,
            "link_path": check_link_path(data.get("link_path")),
            "related": self._related(data.get("related"), slug),
            "wordings": clean_wordings(data.get("wordings"), "wordings"),
            "published": bool(data.get("published")),
            "discord": bool(data.get("discord")),
        }

    def _admin_values(self, data: dict) -> dict:
        """The search settings an admin sets on any article."""
        values = {}
        if "extra_wordings" in data:
            values["extra_wordings"] = clean_wordings(data["extra_wordings"], "extra_wordings")
        if "featured" in data:
            values["featured"] = bool(data["featured"])
        return values

    def _save(self, article: HelpArticle, sync_discord: bool) -> HelpArticle:
        article_search_texts(article)
        article.updated_at = now_utc()
        if sync_discord:
            self.outbox.enqueue(SYNC_HELP_FAQ_TASK, {})
        try:
            db.session.commit()
        except IntegrityError as exc:
            db.session.rollback()
            raise ValidationError(
                "This address is taken.", field="slug", code="SLUG_TAKEN"
            ) from exc
        return article

    @staticmethod
    def _in_channel(article: HelpArticle) -> bool:
        return article.source == HELP_SOURCE_FAQ and article.published and article.discord

    def create(self, data: dict) -> HelpArticle:
        """Write an article of the FAQ, at the end of it.

        Args:
            data: Its fields (see ``HelpArticle``); the search settings included.

        Returns:
            The article.

        Raises:
            ValidationError: If a field is missing, too long or unknown, or its address taken.
        """
        article = HelpArticle(
            source=HELP_SOURCE_FAQ,
            position=self.repo.next_position(HELP_SOURCE_FAQ),
            **self._faq_values(data, None),
            **self._admin_values(data),
        )
        self.repo.add(article)
        logger.info(f"Help article {article.id} created ({sanitize_log_value(article.slug)})")
        return self._save(article, self._in_channel(article))

    def update(self, article_id: int, data: dict) -> HelpArticle:
        """Change an article: every field of the FAQ's, the search settings alone of the guide's.

        Args:
            article_id: The article.
            data: The fields that change (an FAQ article's are checked whole, merged with
                what it holds).

        Returns:
            The article.

        Raises:
            NotFoundError: If it does not exist.
            ValidationError: If a field is refused, or the text of a guide or rules article
                is sent.
        """
        article = self.get(article_id)
        if article.source != HELP_SOURCE_FAQ:
            texts = sorted(set(data) - _GUIDE_FIELDS)
            if texts:
                raise ValidationError(
                    "A guide or rules article's text is changed at its source.",
                    field=texts[0],
                    code="HELP_GUIDE_READ_ONLY",
                )
            for key, value in self._admin_values(data).items():
                setattr(article, key, value)
            return self._save(article, False)
        was_shown = self._in_channel(article)
        merged = {**article.to_dict(), **data}
        for key, value in {
            **self._faq_values(merged, article.id),
            **self._admin_values(data),
        }.items():
            setattr(article, key, value)
        logger.info(f"Help article {article.id} changed")
        return self._save(article, was_shown or self._in_channel(article))

    def delete(self, article_id: int) -> None:
        """Delete an article of the FAQ; others pointing to it forget it.

        Args:
            article_id: The article.

        Raises:
            NotFoundError: If it does not exist.
            ValidationError: If it is a guide or rules article (removed at its source).
        """
        article = self.get(article_id)
        if article.source != HELP_SOURCE_FAQ:
            raise ValidationError(
                "A guide or rules article is removed at its source.", code="HELP_GUIDE_READ_ONLY"
            )
        was_shown = self._in_channel(article)
        for other in self.repo.get_all():
            if article.slug in (other.related or []) and other.source == HELP_SOURCE_FAQ:
                other.related = [s for s in other.related if s != article.slug]
        self.repo.delete(article)
        if was_shown:
            self.outbox.enqueue(SYNC_HELP_FAQ_TASK, {})
        db.session.commit()
        logger.info(f"Help article {article_id} deleted")

    def reorder(self, ids: list[int]) -> list[HelpArticle]:
        """Put the FAQ's articles in a new order (the channel follows it).

        Args:
            ids: Every FAQ article's id, once each.

        Returns:
            Every article, in the new order.

        Raises:
            ValidationError: If the ids are not exactly the FAQ's.
        """
        faq = {a.id: a for a in self.repo.get_all() if a.source == HELP_SOURCE_FAQ}
        if sorted(ids) != sorted(faq):
            raise ValidationError("Every FAQ article, once each.", field="ids")
        for position, article_id in enumerate(ids):
            faq[article_id].position = position
        self.outbox.enqueue(SYNC_HELP_FAQ_TASK, {})
        db.session.commit()
        return self.list_all()

    def set_synonyms(self, text: str, admin_id: str | None) -> str:
        """Replace the club's synonyms.

        Args:
            text: One group per line, commas between.
            admin_id: Who changed them.

        Returns:
            The text kept.

        Raises:
            ValidationError: If it is too long.
        """
        text = (text or "").strip()
        if len(text) > HELP_SYNONYMS_MAX_LENGTH:
            raise ValidationError(
                "Too long.", field="synonyms", details={"limit": HELP_SYNONYMS_MAX_LENGTH}
            )
        self.settings.upsert(HELP_SYNONYMS_KEY, text or None, updated_by_id=admin_id)
        db.session.commit()
        return text

    def list_unanswered(self) -> list[HelpUnansweredSearch]:
        """The questions the search found nothing for.

        Returns:
            The most asked first.
        """
        return self.unanswered.get_most_asked(_UNANSWERED_SHOWN)

    def forget_unanswered(self, search_id: int) -> None:
        """Remove a question from the list, once it is dealt with.

        Args:
            search_id: Its row.

        Raises:
            NotFoundError: If it is not listed.
        """
        row = self.unanswered.get_by_id(search_id)
        if row is None:
            raise NotFoundError("Search not found.", resource_type="HelpUnansweredSearch")
        self.unanswered.delete(row)
        db.session.commit()
