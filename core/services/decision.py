"""The admins' decisions: one asks, the admins vote on Discord, QuestMaster counts.

One vote each, theirs to change until the end, shown by name. The end is checked at each vote:
nothing counts after it, even before the scheduler's job closes the decision. A decision is
adopted when « Pour » reaches its majority of the votes for and against, rejected otherwise, and
comes to nothing under ``DECISION_MIN_VOTES`` of them: an abstention (NSPP) never counts.
The majority, and whether it closes once every admin has voted, are the settings when it was
asked: changing them leaves the open votes alone.

Only its author may close it early or cancel it. Who is an admin is the callers' check.
"""

import logging
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

from config.constants import (
    DECISION_ADOPTED,
    DECISION_AGAINST,
    DECISION_CANCELLED,
    DECISION_CHOICES,
    DECISION_DETAIL_MAX_LENGTH,
    DECISION_FOR,
    DECISION_LINK_MAX_LENGTH,
    DECISION_MAX_DAYS,
    DECISION_MIN_HOURS,
    DECISION_MIN_VOTES,
    DECISION_NO_QUORUM,
    DECISION_REJECTED,
    DECISION_SIMPLE,
    DECISION_SUBJECT_MAX_LENGTH,
    DECISION_THREE_QUARTERS,
    DECISION_TWO_THIRDS,
    DECISION_UNANIMITY,
)
from core.exceptions import DiscordAPIError, NotFoundError, UnauthorizedError, ValidationError
from core.extensions import db
from core.models import Decision, DecisionVote
from core.models.user import get_user_roles
from core.repositories.base import Pagination
from core.repositories.decision import DecisionRepository
from core.services.discord import DiscordService
from core.services.discord_outbox import (
    ANNOUNCE_DECISION_TASK,
    SYNC_DECISION_TASK,
    DiscordOutboxService,
)
from core.services.setting import SettingsService
from core.utils.logger import sanitize_log_value
from core.utils.timezone import now_utc
from core.utils.url import is_https

logger = logging.getLogger(__name__)

#: Whether ``pour`` votes out of ``cast`` (for and against) adopt a decision.
_ADOPTS = {
    DECISION_SIMPLE: lambda pour, cast: 2 * pour > cast,
    DECISION_TWO_THIRDS: lambda pour, cast: 3 * pour >= 2 * cast,
    DECISION_THREE_QUARTERS: lambda pour, cast: 4 * pour >= 3 * cast,
    DECISION_UNANIMITY: lambda pour, cast: pour == cast,
}


@dataclass(frozen=True)
class DecisionDraft:
    """What is asked.

    Attributes:
        subject: What it is about.
        detail: What is decided if it is adopted.
        ends_at: When the vote ends (aware).
        link: Address of the message it comes from, if any.
    """

    subject: str | None
    detail: str | None
    ends_at: datetime
    link: str | None = None


def decision_outcome(votes: list[DecisionVote], majority: str) -> str:
    """What votes lead to.

    Args:
        votes: The votes.
        majority: What adopts the decision, one of ``DECISION_MAJORITIES``.

    Returns:
        ``DECISION_ADOPTED``, ``DECISION_REJECTED`` or ``DECISION_NO_QUORUM``.
    """
    counts = Counter(vote.choice for vote in votes)
    return count_outcome(counts[DECISION_FOR], counts[DECISION_AGAINST], majority)


def count_outcome(pour: int, against: int, majority: str) -> str:
    """What votes for and against lead to; abstentions never count.

    Shared by the decisions and the validations of the admins' projects.

    Args:
        pour: Votes for.
        against: Votes against.
        majority: What adopts it, one of ``DECISION_MAJORITIES``.

    Returns:
        ``DECISION_ADOPTED``, ``DECISION_REJECTED``, or ``DECISION_NO_QUORUM`` under
        ``DECISION_MIN_VOTES`` votes for and against.
    """
    cast = pour + against
    if cast < DECISION_MIN_VOTES:
        return DECISION_NO_QUORUM
    return DECISION_ADOPTED if _ADOPTS[majority](pour, cast) else DECISION_REJECTED


def _clean(value: str | None, field: str, max_length: int) -> str:
    """A required text, trimmed."""
    text = (value or "").strip()
    if not text or len(text) > max_length:
        raise ValidationError(f"1 to {max_length} characters are needed.", field=field)
    return text


def _clean_link(value: str | None) -> str | None:
    link = (value or "").strip()
    if not link:
        return None
    # A parenthesis would end the Markdown link it is shown in.
    if len(link) > DECISION_LINK_MAX_LENGTH or not is_https(link) or ")" in link:
        raise ValidationError("The link must be an https address.", field="link")
    return link


def _is_still_admin(user_id: str, role_id: str) -> bool:
    """Whether someone holds the admin role (no for who left the server)."""
    try:
        return role_id in get_user_roles(user_id)
    except DiscordAPIError as exc:
        if exc.member_gone:
            return False
        raise


class DecisionService:
    """Ask for a decision, vote, close, list."""

    def __init__(self, repository=None, outbox=None, discord_service=None):
        self.repo = repository or DecisionRepository()
        self.outbox = outbox or DiscordOutboxService()
        self.discord = discord_service or DiscordService()

    @staticmethod
    def channel_id() -> str | None:
        """The Discord channel decisions are posted in.

        Returns:
            Its id, None while the setting is empty.
        """
        return SettingsService().get("DECISIONS_CHANNEL_ID") or None

    def create(self, draft: DecisionDraft, author_id: str) -> Decision:
        """Open a vote, posted in the decisions' channel.

        Args:
            draft: What is asked.
            author_id: The admin asking.

        Returns:
            The decision.

        Raises:
            ValidationError: A wrong ``field`` (``subject``, ``detail``, ``link``, or
                ``ends_at`` out of 24 hours to 30 days), or code ``DECISIONS_NO_CHANNEL``.
        """
        if self.channel_id() is None:
            raise ValidationError("No decisions' channel is set.", code="DECISIONS_NO_CHANNEL")
        length = draft.ends_at - now_utc()
        if not timedelta(hours=DECISION_MIN_HOURS) <= length <= timedelta(days=DECISION_MAX_DAYS):
            raise ValidationError("The vote is too short or too long.", field="ends_at")
        settings = SettingsService()
        decision = Decision(
            subject=_clean(draft.subject, "subject", DECISION_SUBJECT_MAX_LENGTH),
            detail=_clean(draft.detail, "detail", DECISION_DETAIL_MAX_LENGTH),
            link=_clean_link(draft.link),
            ends_at=draft.ends_at,
            majority=settings.get_decision_majority(),
            closes_early=settings.is_decision_closed_early(),
            created_by_id=author_id,
        )
        self.repo.add(decision)
        self._sync(decision)
        db.session.commit()
        logger.info(f"Decision {decision.id} asked by user {sanitize_log_value(author_id)}")
        return decision

    def vote(self, decision_id: int, user_id: str, choice: str) -> Decision:
        """Vote, or change one's vote.

        Args:
            decision_id: The decision.
            user_id: The admin.
            choice: One of ``DECISION_CHOICES``.

        Returns:
            The decision, the vote counted.

        Raises:
            NotFoundError: If the decision does not exist.
            ValidationError: An unknown choice, or code ``DECISION_CLOSED``.
        """
        if choice not in DECISION_CHOICES:
            raise ValidationError("Unknown choice.", field="choice")
        decision = self._open(decision_id)
        mine = next((vote for vote in decision.votes if vote.user_id == user_id), None)
        if mine is None:
            decision.votes.append(DecisionVote(user_id=user_id, choice=choice))
        else:
            mine.choice = choice
        self._sync(decision)
        db.session.commit()
        return decision

    def check_author(self, decision_id: int, user_id: str) -> Decision:
        """Make sure someone may close or cancel a decision.

        Args:
            decision_id: The decision.
            user_id: Who wants to.

        Returns:
            The open decision, its row locked until the end of the transaction.

        Raises:
            NotFoundError: If the decision does not exist.
            UnauthorizedError: ``DECISION_NOT_AUTHOR``.
            ValidationError: Code ``DECISION_CLOSED``.
        """
        decision = self._open(decision_id)
        if decision.created_by_id != user_id:
            raise UnauthorizedError(
                "Only its author may do this.", code="DECISION_NOT_AUTHOR", action="decision"
            )
        return decision

    def close(self, decision_id: int, user_id: str) -> Decision:
        """Close one's decision before its end: the votes cast are counted.

        Args:
            decision_id: The decision.
            user_id: Its author.

        Returns:
            The closed decision.

        Raises:
            NotFoundError: If the decision does not exist.
            UnauthorizedError: ``DECISION_NOT_AUTHOR``.
            ValidationError: Code ``DECISION_CLOSED``.
        """
        decision = self.check_author(decision_id, user_id)
        self._count(decision)
        db.session.commit()
        return decision

    def cancel(self, decision_id: int, user_id: str) -> Decision:
        """Cancel one's decision: nothing is counted, its message says so.

        Args:
            decision_id: The decision.
            user_id: Its author.

        Returns:
            The cancelled decision.

        Raises:
            NotFoundError: If the decision does not exist.
            UnauthorizedError: ``DECISION_NOT_AUTHOR``.
            ValidationError: Code ``DECISION_CLOSED``.
        """
        decision = self.check_author(decision_id, user_id)
        decision.outcome, decision.closed_at = DECISION_CANCELLED, now_utc()
        self._sync(decision)
        db.session.commit()
        logger.info(f"Decision {decision.id} cancelled by its author")
        return decision

    def close_due(self) -> int:
        """Close the decisions whose end has come.

        Returns:
            How many.
        """
        due = self.repo.due(now_utc())
        for decision in due:
            self._count(decision)
        db.session.commit()
        return len(due)

    def close_over(self) -> int:
        """Close the decisions that are over: at their end, or every admin having voted.

        Returns:
            How many.
        """
        return self.close_due() + self.close_complete()

    def close_complete(self) -> int:
        """Close the decisions every admin has voted on, for those asked with that setting.

        Asks Discord how many members hold the admin role: a job's work, never a request's. A
        bot holding the role counts as an admin: the vote then lasts until its end.

        Returns:
            How many; none while Discord does not answer.
        """
        role_id = SettingsService().get("DISCORD_ADMIN_ROLE_ID")
        waiting = self.repo.open_with_early_close(now_utc()) if role_id else []
        if not waiting:
            return 0
        try:
            admins = self.discord.get_role_member_counts().get(role_id, 0)
            complete = [d.id for d in waiting if self._everyone_voted(d, role_id, admins)]
        except DiscordAPIError as exc:
            logger.warning(f"Could not tell whether every admin has voted: {exc}")
            return 0
        closed = 0
        for decision_id in complete:
            decision = self.repo.get_locked(decision_id)
            if decision is not None and decision.closed_at is None:
                self._count(decision)
                closed += 1
            db.session.commit()
        return closed

    def list_paginated(self, page: int, per_page: int) -> Pagination:
        """A page of decisions, open or not, the latest first.

        Args:
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of decisions, their author and votes loaded.
        """
        return self.repo.list_latest(page, per_page)

    # -- Helpers --------------------------------------------------------------

    @staticmethod
    def _everyone_voted(decision: Decision, role_id: str, admins: int) -> bool:
        """Whether as many of today's admins voted as there are."""
        voters = [vote.user_id for vote in decision.votes if vote.user_id]
        if not 0 < admins <= len(voters):
            return False
        return sum(_is_still_admin(voter, role_id) for voter in voters) >= admins

    def _open(self, decision_id: int) -> Decision:
        """A decision one may still act on, locked."""
        decision = self.repo.get_locked(decision_id)
        if decision is None:
            raise NotFoundError(
                "Decision not found", resource_type="Decision", resource_id=decision_id
            )
        if decision.closed_at is not None or decision.ends_at <= now_utc():
            raise ValidationError("The vote is over.", code="DECISION_CLOSED")
        return decision

    def _count(self, decision: Decision) -> None:
        """Close a decision on its votes, the result to be posted."""
        decision.outcome, decision.closed_at = (
            decision_outcome(decision.votes, decision.majority),
            now_utc(),
        )
        self._sync(decision)
        self.outbox.enqueue(ANNOUNCE_DECISION_TASK, {"decision_id": decision.id})
        logger.info(f"Decision {decision.id} closed: {decision.outcome}")

    def _sync(self, decision: Decision) -> None:
        self.outbox.enqueue(SYNC_DECISION_TASK, {"decision_id": decision.id})
