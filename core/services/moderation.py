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
from core.models import Infraction, Todo
from core.repositories.base import Pagination
from core.repositories.infraction import InfractionRepository
from core.repositories.todo import TodoRepository
from core.repositories.user import UserRepository
from core.services.discord_directory import DiscordDirectoryService
from core.services.discord_outbox import DiscordOutboxService
from core.services.infraction_discord import SYNC_INFRACTION_POST_TASK
from core.services.rules import PublishedArticle, RulesService, find_article, find_breach
from core.services.setting import SettingsService
from core.utils.discord_channels import channel_url
from core.utils.logger import sanitize_log_value
from core.utils.todo_message import member_id, moderation_post_id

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


@dataclass(frozen=True)
class ModerationPost:
    """A post of the moderation forum an infraction may be linked to.

    Attributes:
        id: The post's (thread's) id.
        name: Its title.
        archived: Whether Discord archived it.
        todo: The task that opened it, if one did.
        about_member: Whether it is about the member: opened by one of their tasks, or naming
            them in its title.
    """

    id: str
    name: str
    archived: bool
    todo: Todo | None
    about_member: bool


class ModerationService:
    """Service layer for moderation infractions.

    Owns validation and the transaction boundary for creating, listing, and
    deleting infractions (warnings) issued against users. An infraction linked to a post of the
    moderation forum is reported there by the bot, through the outbox.
    """

    def __init__(self, repository=None, user_repository=None, rules_service=None, outbox=None):
        self.repo = repository or InfractionRepository()
        self.user_repo = user_repository or UserRepository()
        self.rules = rules_service or RulesService()
        self.outbox = outbox or DiscordOutboxService()
        self.todo_repo = TodoRepository()

    def moderation_posts(self, user_id: str) -> list[ModerationPost]:
        """The posts an infraction against a member may be linked to: theirs first.

        Read from the tasks that opened one and from the scheduler's copy of the forum, never
        from Discord.

        Args:
            user_id: The member.

        Returns:
            The posts of the member's tasks, then the forum's posts naming them, then the others;
            each group the latest first.
        """
        user = self.user_repo.get_by_id(user_id)
        name = (user.name or "").casefold() if user else ""
        tasks = {moderation_post_id(todo): todo for todo in self.todo_repo.with_moderation_post()}
        cached = {post["id"]: post for post in DiscordDirectoryService().moderation_posts()}
        posts = [
            ModerationPost(
                id=post_id,
                name=cached.get(post_id, {}).get("name") or (todo.title if todo else post_id),
                archived=bool(cached.get(post_id, {}).get("archived")),
                todo=todo,
                about_member=bool(todo and member_id(todo) == user_id)
                or bool(name and name in cached.get(post_id, {}).get("name", "").casefold()),
            )
            for post_id in dict.fromkeys([*tasks, *cached])
            for todo in [tasks.get(post_id)]
        ]
        mine = [p for p in posts if p.todo and p.about_member]
        return [
            *mine,
            *[p for p in posts if p.about_member and p not in mine],
            *[p for p in posts if not p.about_member],
        ]

    def _place(self, infraction: Infraction, data: dict) -> None:
        """Link an infraction to its task and its post; its link then leads to the post.

        A new infraction from a task takes the task's post unless another is given.

        Args:
            infraction: The infraction, its ``user_id`` set.
            data: ``todo_id``, ``moderation_post_id`` and ``message_link``, each optional.

        Raises:
            ValidationError: If the task does not exist or is about someone else (``todo_id``),
                the post is not one of the moderation forum (``moderation_post_id``), or the
                link is not an https URL (``message_link``).
        """
        if "todo_id" in data:
            todo = self.todo_repo.get_by_id(data["todo_id"]) if data["todo_id"] else None
            if data["todo_id"] and (
                todo is None or member_id(todo) not in (None, infraction.user_id)
            ):
                raise ValidationError("No such task about this member.", field="todo_id")
            infraction.todo_id = todo.id if todo else None
            if todo and infraction.id is None and "moderation_post_id" not in data:
                infraction.moderation_post_id = moderation_post_id(todo)
        if "moderation_post_id" in data:
            post_id = data["moderation_post_id"] or None
            # Its own post is kept as it is, even once out of the scheduler's copy of the forum.
            if (
                post_id
                and post_id != infraction.moderation_post_id
                and post_id not in {p.id for p in self.moderation_posts(infraction.user_id)}
            ):
                raise ValidationError(
                    "Not a post of the moderation forum.", field="moderation_post_id"
                )
            infraction.moderation_post_id = post_id
        if infraction.moderation_post_id:
            guild_id = SettingsService().get("DISCORD_GUILD_ID")
            infraction.message_link = channel_url(guild_id, infraction.moderation_post_id)
        elif "message_link" in data:
            infraction.message_link = _clean_message_link(data["message_link"])

    def _report(self, infraction: Infraction, former_post: str | None) -> None:
        """Have the bot report an infraction in its post, its message moved with it.

        Args:
            infraction: The infraction, flushed.
            former_post: The post it was linked to before this change.
        """
        if infraction.post_message_id and former_post != infraction.moderation_post_id:
            self.outbox.enqueue(
                "delete_message",
                {"channel_id": former_post, "message_id": infraction.post_message_id},
            )
            infraction.post_message_id = None
        if infraction.moderation_post_id:
            self.outbox.enqueue(SYNC_INFRACTION_POST_TASK, {"infraction_id": infraction.id})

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
                force) and ``rule_breach_id`` (a breach of it), ``todo_id`` (the task
                it comes from), ``moderation_post_id`` (its post; a task's by default),
                ``message_link`` (a free link, without a post), ``admin_id``, and
                ``created_at`` (optional issue date to backfill history; defaults to now).

        Returns:
            The created Infraction instance.

        Raises:
            ValidationError: If the reason is empty, the severity unknown, the
                article not in force, the breach not of it, the task or the post unknown, or
                the message link not an https URL.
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
            user_id=user_id, reason=reason, severity=severity, admin_id=data.get("admin_id")
        )
        self._place(infraction, data)
        self._cite(infraction, data.get("rule_article_id"), data.get("rule_breach_id"))
        if data.get("created_at") is not None:
            infraction.created_at = data["created_at"]

        self.repo.add(infraction)
        db.session.flush()
        self._report(infraction, None)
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
                rule_breach_id, todo_id, moderation_post_id, message_link, created_at).

        Returns:
            The updated Infraction instance.

        Raises:
            NotFoundError: If the infraction does not exist.
            ValidationError: If a provided reason is empty, the severity unknown,
                the article not in force, the breach not of it, the task or the post unknown,
                or the message link not an https URL.
        """
        infraction = self.get_by_id(infraction_id)
        former_post = infraction.moderation_post_id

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
        self._place(infraction, data)
        if "created_at" in data and data["created_at"] is not None:
            infraction.created_at = data["created_at"]

        self._report(infraction, former_post)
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
        if infraction.post_message_id:
            self.outbox.enqueue(
                "delete_message",
                {
                    "channel_id": infraction.moderation_post_id,
                    "message_id": infraction.post_message_id,
                },
            )
        self.repo.delete(infraction)
        db.session.commit()
        logger.info(f"Infraction {infraction_id} deleted")
