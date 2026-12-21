"""Moderation service for in-app infractions (warnings)."""

import logging
from dataclasses import dataclass
from urllib.parse import urlsplit

from config.constants import (
    INFRACTION_SEVERITY_LABELS,
    INFRACTION_SEVERITY_REMINDER,
    INFRACTION_SEVERITY_WARNING,
)
from core.exceptions import NotFoundError, ValidationError
from core.extensions import db
from core.models import Infraction
from core.repositories.base import Pagination
from core.repositories.infraction import InfractionRepository
from core.repositories.user import UserRepository
from core.services.rules import PublishedArticle, RulesService, find_article, find_breach
from core.utils.logger import sanitize_log_value

logger = logging.getLogger(__name__)


def _clean_message_link(raw: str | None) -> str | None:
    """Check the link to the moderated message: an https URL, or nothing.

    The admin pages open it as a link, so another scheme (``javascript:``) must
    never be stored, whatever path the infraction comes from (the admin, or the
    ``/avertir`` slash command).

    Args:
        raw: The link as given.

    Returns:
        The trimmed link, or None when empty.

    Raises:
        ValidationError: If it is not an absolute https URL.
    """
    link = (raw or "").strip()
    if not link:
        return None
    parts = urlsplit(link)
    if parts.scheme.lower() != "https" or not parts.netloc:
        raise ValidationError("The message link must be an https URL.", field="message_link")
    return link


@dataclass(frozen=True)
class SanctionPlan:
    """What the sanctions table plans for a member's next infraction of a breach.

    Attributes:
        occurrence: The how-manieth time it would be (1 the first time).
        step: The sanction planned then: the table's last one past its end.
        warnings: The warnings the member already has, whatever the breach (they add up).
    """

    occurrence: int
    step: dict
    warnings: int


def plan_sanction(infractions: list[Infraction], article_id: int, breach: dict) -> SanctionPlan:
    """The sanction a breach's table plans, after a member's infractions.

    Args:
        infractions: The member's infractions.
        article_id: The article the breach is of.
        breach: The breach (its ``id`` and ``steps``).

    Returns:
        The plan.
    """
    occurrence = 1 + sum(
        1
        for infraction in infractions
        if infraction.rule_article_id == article_id and infraction.rule_breach_id == breach["id"]
    )
    steps = breach["steps"]
    warnings = sum(1 for i in infractions if i.severity == INFRACTION_SEVERITY_WARNING)
    return SanctionPlan(occurrence, steps[min(occurrence, len(steps)) - 1], warnings)


class ModerationService:
    """Service layer for moderation infractions.

    Owns validation and the transaction boundary for creating, listing, and
    deleting infractions (warnings) issued against users.
    """

    def __init__(self, repository=None, user_repository=None, rules_service=None):
        self.repo = repository or InfractionRepository()
        self.user_repo = user_repository or UserRepository()
        self.rules = rules_service or RulesService()

    def _cite(self, infraction: Infraction, article_id: int | None, breach_id: str | None) -> None:
        """Name the article breached, and how, as the version in force has it.

        An article already named keeps its version while it holds the breach; naming one
        replaces the typed text of an old infraction. None unnames it and leaves that text.

        Args:
            infraction: The infraction.
            article_id: The article, or None.
            breach_id: A breach of its sanctions table, or None.

        Raises:
            ValidationError: If no version in force holds the article (``rule_article_id``), or
                the article has no such breach (``rule_breach_id``).
        """
        if article_id is None:
            infraction.rule_version_id = infraction.rule_article_id = None
            infraction.rule_breach_id = None
            return
        found = (
            self.cited_article(infraction) if article_id == infraction.rule_article_id else None
        )
        if found is None or (breach_id and find_breach(found.article, breach_id) is None):
            found = self.rules.published_article(article_id)
        if found is None:
            raise ValidationError(
                "This article is not in the rules in force.", field="rule_article_id"
            )
        if breach_id is not None and find_breach(found.article, breach_id) is None:
            raise ValidationError("The article has no such breach.", field="rule_breach_id")
        infraction.rule_version_id = found.version_id
        infraction.rule_article_id = article_id
        infraction.rule_breach_id = breach_id
        infraction.rule_article = None

    @staticmethod
    def cited_article(infraction: Infraction) -> PublishedArticle | None:
        """The article an infraction names, as it read in the version then in force.

        Args:
            infraction: The infraction.

        Returns:
            Its document, number and snapshot, or None when it names none (or only typed text).
        """
        return find_article(infraction.rule_version, infraction.rule_article_id)

    @staticmethod
    def cited_breach(infraction: Infraction) -> dict | None:
        """The breach an infraction names, as its article's table then read.

        Args:
            infraction: The infraction.

        Returns:
            The breach, or None when it names none.
        """
        cited = ModerationService.cited_article(infraction)
        return find_breach(cited.article, infraction.rule_breach_id) if cited else None

    def planned_sanction(self, user_id: str, article_id: int, breach_id: str) -> SanctionPlan:
        """What the sanctions table plans if a member breaches an article that way once more.

        Only a proposal: the admins choose the infraction's severity, and act on Discord.

        Args:
            user_id: The member.
            article_id: An article in force.
            breach_id: A breach of its table.

        Returns:
            The plan.

        Raises:
            ValidationError: If the rules in force have no such breach (``rule_breach_id``).
        """
        found = self.rules.published_article(article_id)
        breach = find_breach(found.article, breach_id) if found else None
        if breach is None:
            raise ValidationError("No such breach in force.", field="rule_breach_id")
        return plan_sanction(self.repo.list_for_user(user_id), article_id, breach)

    def list_paginated(
        self,
        page: int = 1,
        per_page: int = 25,
        search: str | None = None,
        severity: int | None = None,
    ) -> Pagination:
        """Return a paginated, optionally searched and filtered, list of infractions.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            search: Optional term matched against rule/reason/user.
            severity: Optional exact severity level to keep.

        Returns:
            Pagination result of Infraction instances.
        """
        return self.repo.paginate(page=page, per_page=per_page, search=search, severity=severity)

    def list_for_user(self, user_id: str) -> list[Infraction]:
        """Return every infraction issued against a user, newest first.

        Args:
            user_id: Discord ID of the warned user.

        Returns:
            List of Infraction instances.
        """
        return self.repo.list_for_user(user_id)

    def get_by_id(self, infraction_id: int) -> Infraction:
        """Return an infraction by ID.

        Args:
            infraction_id: Primary key of the infraction.

        Returns:
            Infraction instance.

        Raises:
            NotFoundError: If no infraction has the given ID.
        """
        infraction = self.repo.get_by_id(infraction_id)
        if not infraction:
            raise NotFoundError(
                f"Infraction with id {infraction_id} not found",
                resource_type="Infraction",
                resource_id=infraction_id,
            )
        return infraction

    def create(self, user_id: str, data: dict) -> Infraction:
        """Create an infraction against a user.

        Args:
            user_id: Discord ID of the warned user (must exist).
            data: Infraction fields — ``reason`` (required), ``severity``
                (defaults to a reminder), ``rule_article_id`` (an article in
                force) and ``rule_breach_id`` (a breach of it), ``message_link``,
                ``admin_id``, and ``created_at`` (optional issue date to
                backfill history; defaults to now).

        Returns:
            The created Infraction instance.

        Raises:
            ValidationError: If the reason is empty, the severity unknown, the
                article not in force, the breach not of it or the message link not an https URL.
            NotFoundError: If the warned user does not exist.
        """
        reason = (data.get("reason") or "").strip()
        if not reason:
            raise ValidationError("A reason is required.", field="reason")
        severity = data.get("severity", INFRACTION_SEVERITY_REMINDER)
        if severity not in INFRACTION_SEVERITY_LABELS:
            raise ValidationError("Unknown severity level.", field="severity")
        if not self.user_repo.get_by_id(user_id):
            raise NotFoundError(
                f"User with id {user_id} not found",
                resource_type="User",
                resource_id=user_id,
            )

        infraction = Infraction(
            user_id=user_id,
            reason=reason,
            severity=severity,
            message_link=_clean_message_link(data.get("message_link")),
            admin_id=data.get("admin_id"),
        )
        self._cite(infraction, data.get("rule_article_id"), data.get("rule_breach_id"))
        if data.get("created_at") is not None:
            infraction.created_at = data["created_at"]

        self.repo.add(infraction)
        db.session.commit()
        logger.info(
            f"Infraction {infraction.id} created for user "
            f"{sanitize_log_value(user_id)} (severity={severity})"
        )
        return infraction

    def update(self, infraction_id: int, data: dict) -> Infraction:
        """Update an existing infraction.

        Args:
            infraction_id: Primary key of the infraction to update.
            data: Fields to update (reason, severity, rule_article_id with
                rule_breach_id, message_link, created_at).

        Returns:
            The updated Infraction instance.

        Raises:
            NotFoundError: If the infraction does not exist.
            ValidationError: If a provided reason is empty, the severity unknown,
                the article not in force, the breach not of it or the message link not an
                https URL.
        """
        infraction = self.get_by_id(infraction_id)

        if "reason" in data:
            reason = (data["reason"] or "").strip()
            if not reason:
                raise ValidationError("A reason is required.", field="reason")
            infraction.reason = reason
        if "severity" in data:
            severity = data["severity"]
            if severity not in INFRACTION_SEVERITY_LABELS:
                raise ValidationError("Unknown severity level.", field="severity")
            infraction.severity = severity
        if "rule_article_id" in data:
            self._cite(infraction, data["rule_article_id"], data.get("rule_breach_id"))
        if "message_link" in data:
            infraction.message_link = _clean_message_link(data["message_link"])
        if "created_at" in data and data["created_at"] is not None:
            infraction.created_at = data["created_at"]

        db.session.commit()
        logger.info(f"Infraction {infraction_id} updated")
        return infraction

    def delete(self, infraction_id: int) -> None:
        """Delete an infraction.

        Args:
            infraction_id: Primary key of the infraction to remove.

        Raises:
            NotFoundError: If the infraction does not exist.
        """
        infraction = self.get_by_id(infraction_id)
        self.repo.delete(infraction)
        db.session.commit()
        logger.info(f"Infraction {infraction_id} deleted")
