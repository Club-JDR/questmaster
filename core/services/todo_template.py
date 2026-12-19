"""Templates of the common requests: how to recognise one, and what its task then holds.

A template is looked for when an admin makes a task of a member's message (its subtasks are
proposed in the form, to correct) and when a report comes in (they are added at once).
"""

import logging
import re
from collections.abc import Collection

from sqlalchemy.exc import IntegrityError

from config.constants import (
    TODO_BUTTON_LABEL_MAX_LENGTH,
    TODO_BUTTON_PERSON,
    TODO_BUTTON_TASK,
    TODO_BUTTON_URL_MAX_LENGTH,
    TODO_ORIGIN_MESSAGE,
    TODO_ORIGINS,
    TODO_STEP_MAX_LENGTH,
    TODO_TEMPLATE_KEYWORD_MAX_LENGTH,
    TODO_TEMPLATE_MAX_KEYWORDS,
    TODO_TEMPLATE_MAX_STEPS,
    TODO_TEMPLATE_NAME_MAX_LENGTH,
)
from core.exceptions import NotFoundError, ValidationError
from core.extensions import db
from core.models import TodoTemplate
from core.repositories.todo import TodoTemplateRepository
from core.utils.logger import sanitize_log_value
from core.utils.todo_detection import count_keywords, normalize

logger = logging.getLogger(__name__)


def _name_taken() -> ValidationError:
    return ValidationError("A template already has this name.", field="name")


def _texts(values: Collection[str], field: str, count: int, length: int) -> list[str]:
    """Texts trimmed, without the empty and repeated ones; refused when too many or too long."""
    cleaned = list({normalize(value): value.strip() for value in values if value.strip()}.values())
    if len(cleaned) > count or any(len(value) > length for value in cleaned):
        raise ValidationError(
            f"Too many {field}, or one too long.",
            field=field,
            details={"count": count, "limit": length},
        )
    return cleaned


def _button(label: str | None, url: str | None) -> tuple[str | None, str | None]:
    """A button's text and address, both or neither; refused when Discord would not take them."""
    label, url = (label or "").strip(), (url or "").strip()
    if not label and not url:
        return None, None
    if not label or len(label) > TODO_BUTTON_LABEL_MAX_LENGTH:
        raise ValidationError("The button needs a short text.", field="button_label")
    filled = url.replace(TODO_BUTTON_TASK, "1").replace(TODO_BUTTON_PERSON, "1")
    # A path of this site (not « // », another site's), or an https address.
    if len(url) > TODO_BUTTON_URL_MAX_LENGTH or not re.fullmatch(
        r"(?:https://[^\s/{}\\]+(?:[/?#][^\s{}]*)?|/(?![/\\])[^\s{}]*)", filled
    ):
        raise ValidationError("The button needs a path or an https address.", field="button_url")
    return label, url


def button_of(template: TodoTemplate | None) -> dict | None:
    """The button a template gives its tasks.

    Args:
        template: The template, if any.

    Returns:
        ``label`` and ``url`` (see ``TodoTemplate.button_url``), or None.
    """
    if template is None or not template.button_url:
        return None
    return {"label": template.button_label, "url": template.button_url}


class TodoTemplateService:
    """Keep the templates, and find the one a request matches."""

    def __init__(self, repository=None):
        self.repo = repository or TodoTemplateRepository()

    # -- Detection --------------------------------------------------------------

    def match(self, origin: str, text: str) -> TodoTemplate | None:
        """The template a request matches.

        Args:
            origin: Where it comes from (one of ``TODO_ORIGINS``).
            text: What it says.

        Returns:
            The enabled one with the most keywords found, the first by name if several; one
            without keywords comes last. None when none matches.
        """
        found = [
            (count_keywords(text, template.keywords), template)
            for template in self.repo.get_all_ordered()
            if template.enabled and origin in template.origins
        ]
        fitting = [pair for pair in found if pair[0] or not pair[1].keywords]
        return max(fitting, key=lambda pair: pair[0])[1] if fitting else None

    def kept_button(self, template_id: int | None, labels: Collection[str]) -> dict | None:
        """The button of a task whose subtasks were proposed from a template.

        Args:
            template_id: The template, if any.
            labels: The subtasks the admin sent.

        Returns:
            The template's button; None when the admin removed all its subtasks: it did not
            fit the request.
        """
        template = self.repo.get_by_id(template_id) if template_id else None
        if template is None:
            return None
        sent = {normalize(label) for label in labels}
        kept = not template.steps or any(normalize(step) in sent for step in template.steps)
        return button_of(template) if kept else None

    # -- The admin page ---------------------------------------------------------

    def get_all(self) -> list[TodoTemplate]:
        """Every template.

        Returns:
            The templates, by name.
        """
        return self.repo.get_all_ordered()

    def get(self, template_id: int) -> TodoTemplate:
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
                "Template not found", resource_type="TodoTemplate", resource_id=template_id
            )
        return template

    def create(self, data: dict) -> TodoTemplate:
        """Add a template.

        Args:
            data: ``name``, ``origins``, ``keywords``, ``steps``, ``button_label``,
                ``button_url`` and ``enabled``.

        Returns:
            The template.

        Raises:
            ValidationError: A missing, known or too long name, no or an
                unknown origin, no keyword for the members' messages, a button without
                its text or a valid address, too
                many keywords or subtasks (``details.field``).
        """
        return self._save(TodoTemplate(), data)

    def update(self, template_id: int, changes: dict) -> TodoTemplate:
        """Change a template; the tasks it already filled stay as they are.

        Args:
            template_id: The template.
            changes: Any of the fields of ``create``.

        Returns:
            The template.

        Raises:
            NotFoundError: If it does not exist.
            ValidationError: As for ``create``.
        """
        template = self.get(template_id)
        return self._save(template, {**template.to_dict(), **changes})

    def delete(self, template_id: int) -> None:
        """Delete a template; the tasks it already filled stay as they are.

        Args:
            template_id: The template.

        Raises:
            NotFoundError: If it does not exist.
        """
        self.repo.delete(self.get(template_id))
        db.session.commit()
        logger.info(f"Todo template {template_id} deleted")

    def _save(self, template: TodoTemplate, data: dict) -> TodoTemplate:
        """Check a template's fields, then commit them."""
        for field, value in self._checked(data).items():
            setattr(template, field, value)
        try:
            self.repo.add(template)
            db.session.commit()
        except IntegrityError as exc:
            db.session.rollback()
            raise _name_taken() from exc
        logger.info(f"Todo template {template.id} saved: {sanitize_log_value(template.name)}")
        return template

    @staticmethod
    def _checked(data: dict) -> dict:
        """A template's fields, cleaned."""
        name = (data.get("name") or "").strip()
        if not name or len(name) > TODO_TEMPLATE_NAME_MAX_LENGTH:
            raise ValidationError(
                "A name is required, not too long.",
                field="name",
                details={"limit": TODO_TEMPLATE_NAME_MAX_LENGTH},
            )
        origins = [origin for origin in TODO_ORIGINS if origin in data["origins"]]
        if not origins or set(data["origins"]) - set(origins):
            raise ValidationError("At least one known origin is needed.", field="origins")
        keywords = _texts(
            data["keywords"],
            "keywords",
            TODO_TEMPLATE_MAX_KEYWORDS,
            TODO_TEMPLATE_KEYWORD_MAX_LENGTH,
        )
        # Without one, every message added to the todo would match.
        if TODO_ORIGIN_MESSAGE in origins and not keywords:
            raise ValidationError("The members' messages need a keyword.", field="keywords")
        label, url = _button(data.get("button_label"), data.get("button_url"))
        return {
            "name": name,
            "origins": origins,
            "keywords": keywords,
            "steps": _texts(data["steps"], "steps", TODO_TEMPLATE_MAX_STEPS, TODO_STEP_MAX_LENGTH),
            "button_label": label,
            "button_url": url,
            "enabled": data.get("enabled", True),
        }
