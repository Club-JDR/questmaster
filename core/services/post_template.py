"""What the news articles start from: the templates, and the monthly news' draft.

A template is copied into an article, its placeholders replaced: the month's words anywhere, the
blocks built from QuestMaster's games in the content alone. Once a month, the one marked so gives
a draft about the month before, and the admins a task to proofread it: it is never published by
itself.
"""

import logging
from datetime import date, datetime, timedelta

from sqlalchemy.exc import IntegrityError

from config.constants import (
    MONTHLY_NEWS_LAST_DAY,
    POST_TEMPLATE_BLOCKS,
    POST_TEMPLATE_NAME_MAX_LENGTH,
    POST_TEMPLATE_WORDS,
    STATS_PERIOD_MONTH,
)
from core.exceptions import NotFoundError, ValidationError
from core.extensions import db
from core.models import Post, PostTemplate
from core.repositories.game_session import GameSessionRepository
from core.repositories.post_template import PostTemplateRepository
from core.repositories.setting import SettingRepository
from core.services.content import ContentService
from core.services.media import MediaService
from core.services.todo import TodoService
from core.utils.logger import sanitize_log_value
from core.utils.post_placeholders import (
    month_blocks,
    month_words,
    placeholders,
    replace_placeholders,
)
from core.utils.stats_period import resolve_period
from core.utils.timezone import now_utc, to_local

logger = logging.getLogger(__name__)

#: The last month whose news was drafted (``YYYY-MM``), in the settings' table.
LAST_MONTHLY_NEWS_KEY = "site_monthly_news_last"

# The texts naming the month; the content also takes the blocks.
_TEXTS = ("title", "excerpt", "seo_title", "meta_description", "focus_keyphrase")
_IMAGES = ("cover_media_id", "og_image_media_id")
_BODY = "body_md"


def previous_month(day: date) -> date:
    """The month before a day's.

    Args:
        day: The day.

    Returns:
        Its first day.
    """
    return (day.replace(day=1) - timedelta(days=1)).replace(day=1)


def _check_placeholders(values: dict) -> None:
    """Refuse a placeholder that would stay as typed, or a block out of the content."""
    for field in (*_TEXTS, _BODY):
        known = {*POST_TEMPLATE_WORDS, *(POST_TEMPLATE_BLOCKS if field == _BODY else ())}
        unknown = [name for name in placeholders(values[field]) if name not in known]
        if unknown:
            raise ValidationError(
                "Unknown placeholder.",
                field=field,
                code="UNKNOWN_PLACEHOLDER",
                details={"placeholder": f"{{{unknown[0]}}}"},
            )


class PostTemplateService:
    """Keep the templates, fill them for a month, draft the monthly news."""

    def __init__(self, repository=None, content_service=None, todo_service=None):
        self.repo = repository or PostTemplateRepository()
        self.content = content_service or ContentService()
        self.todos = todo_service or TodoService()
        self.media = MediaService()
        self.sessions = GameSessionRepository()
        self.stored = SettingRepository()

    # -- The admin page ---------------------------------------------------------

    def get_all(self) -> list[PostTemplate]:
        """Every template.

        Returns:
            The templates, by name.
        """
        return self.repo.get_all_ordered()

    def get(self, template_id: int) -> PostTemplate:
        """A template.

        Args:
            template_id: The template.

        Returns:
            The template.

        Raises:
            NotFoundError: If it does not exist.
        """
        template = self.repo.get_by_id(template_id)
        if template is None:
            raise NotFoundError(
                "Template not found", resource_type="PostTemplate", resource_id=template_id
            )
        return template

    def create(self, data: dict) -> PostTemplate:
        """Add a template.

        Args:
            data: Its name, the article's texts, images and SEO fields, ``announce`` and
                ``monthly`` (it then takes the place of the one that was).

        Returns:
            The template.

        Raises:
            ValidationError: A missing, known or too long ``name``, no ``title``, an image out
                of the library, or code ``UNKNOWN_PLACEHOLDER`` (``details.placeholder``).
        """
        return self._save(PostTemplate(), data)

    def update(self, template_id: int, data: dict) -> PostTemplate:
        """Replace a template; the articles made from it stay as they are.

        Args:
            template_id: The template.
            data: As for ``create``.

        Returns:
            The template.

        Raises:
            NotFoundError: If it does not exist.
            ValidationError: As for ``create``.
        """
        return self._save(self.get(template_id), data)

    def delete(self, template_id: int) -> None:
        """Delete a template; the articles made from it stay as they are.

        Args:
            template_id: The template.

        Raises:
            NotFoundError: If it does not exist.
        """
        self.repo.delete(self.get(template_id))
        db.session.commit()
        logger.info(f"Post template {template_id} deleted")

    def _save(self, template: PostTemplate, data: dict) -> PostTemplate:
        """Check a template's fields, then commit them."""
        values = self._checked(data)
        if values["monthly"]:
            current = self.repo.get_monthly()
            if current is not None and current is not template:
                current.monthly = False
        for field, value in values.items():
            setattr(template, field, value)
        try:
            self.repo.add(template)
            db.session.commit()
        except IntegrityError as exc:
            db.session.rollback()
            raise ValidationError("A template already has this name.", field="name") from exc
        logger.info(f"Post template {template.id} saved: {sanitize_log_value(template.name)}")
        return template

    def _checked(self, data: dict) -> dict:
        """A template's fields, cleaned."""
        name = (data.get("name") or "").strip()
        if not name or len(name) > POST_TEMPLATE_NAME_MAX_LENGTH:
            raise ValidationError(
                "A name is required, not too long.",
                field="name",
                details={"limit": POST_TEMPLATE_NAME_MAX_LENGTH},
            )
        values = {field: (data.get(field) or "").strip() or None for field in _TEXTS}
        if values["title"] is None:
            raise ValidationError("Title is required.", field="title")
        values[_BODY] = (data.get(_BODY) or "").strip()
        _check_placeholders(values)
        for field in _IMAGES:
            values[field] = self.media.resolve_image(data.get(field), field=field)[0]
        return {
            "name": name,
            **values,
            "announce": bool(data.get("announce")),
            "monthly": bool(data.get("monthly")),
        }

    # -- Articles ---------------------------------------------------------------

    def fill(self, template_id: int, month: date) -> dict:
        """What an article made from a template starts with; nothing is saved.

        Args:
            template_id: The template.
            month: A day of the month it is about.

        Returns:
            The article's texts, its placeholders replaced, images and ``announce``.

        Raises:
            NotFoundError: If the template does not exist.
            ValidationError: A month out of the statistics' years.
        """
        return self._filled(self.get(template_id), month)

    def _filled(self, template: PostTemplate, month: date) -> dict:
        words = month_words(month)
        texts = {field: replace_placeholders(getattr(template, field), words) for field in _TEXTS}
        period = resolve_period(STATS_PERIOD_MONTH, year=month.year, month=month.month)
        blocks = {}
        if set(placeholders(template.body_md)) & set(POST_TEMPLATE_BLOCKS):
            # What was played: the current month stops now.
            end = min(period.end, now_utc())
            played = self.sessions.find_played(period.start, end)
            players = self.sessions.count_players({session.game_id for session in played})
            blocks = month_blocks(played, players)
        return {
            **texts,
            _BODY: replace_placeholders(template.body_md, {**words, **blocks}),
            **{field: getattr(template, field) for field in _IMAGES},
            "announce": template.announce,
        }

    def draft_monthly_news(self, now: datetime | None = None) -> Post | None:
        """Draft the news of the month before, and ask the admins to proofread it.

        Once a month, in its first days: a draft deleted since does not come back.

        Args:
            now: The current instant, by default.

        Returns:
            The draft; None out of these days, without a monthly template, or when the
            month's was already made.
        """
        today = to_local(now or now_utc()).date()
        template = self.repo.get_monthly() if today.day <= MONTHLY_NEWS_LAST_DAY else None
        if template is None:
            return None
        month = previous_month(today)
        key = f"{month:%Y-%m}"
        last = self.stored.get_by_key(LAST_MONTHLY_NEWS_KEY)
        if last is not None and last.value == key:
            return None
        post = self.content.add_draft(self._filled(template, month))
        self.todos.add_news_review(post)
        self.stored.upsert(LAST_MONTHLY_NEWS_KEY, key)
        db.session.commit()
        logger.info(f"Monthly news of {key} drafted as post {post.id}")
        return post
