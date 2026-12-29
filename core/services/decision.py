"""The admins' decisions: one asks, the admins vote on Discord, QuestMaster counts.

One vote each, theirs to change until the end, shown by name. The end is checked at each vote:
nothing counts after it, even before the scheduler's job closes the decision. A decision is
adopted when « Pour » reaches its majority of the votes for and against, rejected otherwise, and
comes to nothing under its minimum of them: an abstention (NSPP) never counts.
The majority, the minimum and whether it closes once every admin has voted are the settings when
it was asked: changing them leaves the open votes alone.

Only its author may close it early or cancel it. Any admin may edit it. An open one: its text and
end, no reason asked; it keeps its votes unless the edit resets them (the admins are then asked
to vote again). A closed one: its votes alone, saying why; it is counted again with its own
rules, and a changed outcome is announced again. Every edit is kept. Who is an admin is the
callers' check.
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
    DECISION_EDIT_REASON_MAX_LENGTH,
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
from core.models import Decision, DecisionEdit, DecisionEditVote, DecisionVote
from core.models.user import get_user_roles
from core.repositories.base import Pagination
from core.repositories.decision import DecisionRepository
from core.repositories.user import UserRepository
from core.services.discord import DiscordService
from core.services.discord_outbox import (
    ANNOUNCE_DECISION_EDIT_TASK,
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


@dataclass(frozen=True)
class DecisionChange:
    """What an admin changes in a decision; None leaves a field as it is.

    An open decision: its text and end, and whether its votes are reset. A closed one: its votes
    alone, and why.

    Attributes:
        subject: The new subject (open).
        detail: What is decided if it is adopted, rewritten (open).
        link: The new link; empty removes it (open).
        ends_at: The new end, aware (open).
        reset_votes: Whether its votes are cleared, to be cast again (open).
        votes: Every known voter's choice, by user id (closed): a voter left out loses their
            vote. A deleted account's vote is never touched.
        reason: Why the votes are corrected (closed, required).
    """

    subject: str | None = None
    detail: str | None = None
    link: str | None = None
    ends_at: datetime | None = None
    reset_votes: bool = False
    votes: dict[str, str] | None = None
    reason: str | None = None


def decision_outcome(
    votes: list[DecisionVote], majority: str, min_votes: int = DECISION_MIN_VOTES
) -> str:
    """What votes lead to.

    Args:
        votes: The votes.
        majority: What adopts the decision, one of ``DECISION_MAJORITIES``.
        min_votes: Votes for or against under which nothing is decided.

    Returns:
        ``DECISION_ADOPTED``, ``DECISION_REJECTED`` or ``DECISION_NO_QUORUM``.
    """
    counts = Counter(vote.choice for vote in votes)
    return count_outcome(counts[DECISION_FOR], counts[DECISION_AGAINST], majority, min_votes)


def count_outcome(
    pour: int, against: int, majority: str, min_votes: int = DECISION_MIN_VOTES
) -> str:
    """What votes for and against lead to; abstentions never count.

    Shared by the decisions and the validations of the admins' projects.

    Args:
        pour: Votes for.
        against: Votes against.
        majority: What adopts it, one of ``DECISION_MAJORITIES``.
        min_votes: Votes for or against under which nothing is decided.

    Returns:
        ``DECISION_ADOPTED``, ``DECISION_REJECTED``, or ``DECISION_NO_QUORUM`` under
        ``min_votes`` votes for and against.
    """
    cast = pour + against
    if cast < min_votes:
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


def _check_end(ends_at: datetime) -> datetime:
    """A new end of an open vote: to come, at most ``DECISION_MAX_DAYS`` from now."""
    if not now_utc() < ends_at <= now_utc() + timedelta(days=DECISION_MAX_DAYS):
        raise ValidationError("The vote is too short or too long.", field="ends_at")
    return ends_at


def _wanted(change: DecisionChange) -> dict:
    """The fields a change sets, checked."""
    wanted = {}
    if change.subject is not None:
        wanted["subject"] = _clean(change.subject, "subject", DECISION_SUBJECT_MAX_LENGTH)
    if change.detail is not None:
        wanted["detail"] = _clean(change.detail, "detail", DECISION_DETAIL_MAX_LENGTH)
    if change.link is not None:
        wanted["link"] = _clean_link(change.link)
    if change.ends_at is not None:
        wanted["ends_at"] = change.ends_at
    return wanted


def _stored(value):
    """A field's value as an edit keeps it (JSON)."""
    return value.isoformat() if isinstance(value, datetime) else value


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
            min_votes=settings.get_decision_min_votes(),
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

    def edit(self, decision_id: int, change: DecisionChange, editor_id: str) -> Decision:
        """Edit a decision: an open one's text and end, a closed one's votes (saying why).

        The edit is kept and shown on Discord.

        Args:
            decision_id: The decision.
            change: What changes.
            editor_id: The admin editing it.

        Returns:
            The decision as edited.

        Raises:
            NotFoundError: If the decision does not exist.
            ValidationError: A wrong ``field`` (``subject``, ``detail``, ``link``, ``ends_at``,
                ``votes``, ``reason`` for a closed one), or code ``DECISION_OPEN`` (votes or a
                reason for an open decision), ``DECISION_CLOSED`` (anything but its votes for a
                closed one, or one whose end has come), ``DECISION_CANCELLED`` (a cancelled
                one), ``DECISION_UNCHANGED``; a vote added for someone who is no admin
                (``votes``).
        """
        decision = self._get_locked(decision_id)
        self._check_editable(decision, change)
        before = decision.outcome
        edit = DecisionEdit(user_id=editor_id)
        if decision.closed_at is None:
            edit.changes = self._apply(decision, _wanted(change))
            if change.reset_votes and decision.votes:
                decision.votes.clear()
                edit.reset_votes = True
        else:
            edit.reason = _clean(change.reason, "reason", DECISION_EDIT_REASON_MAX_LENGTH)
            edit.votes = self._correct_votes(decision, change.votes)
            edit.changes = self._recount(decision) if edit.votes else []
        if not (edit.changes or edit.votes or edit.reset_votes):
            raise ValidationError("Nothing changed.", code="DECISION_UNCHANGED")
        decision.edits.append(edit)
        self._sync(decision)
        db.session.flush()
        if edit.reset_votes or decision.outcome != before:
            self.outbox.enqueue(ANNOUNCE_DECISION_EDIT_TASK, {"edit_id": edit.id})
        db.session.commit()
        logger.info(f"Decision {decision.id} edited by user {sanitize_log_value(editor_id)}")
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
            Pagination of decisions, their author, votes and edits loaded.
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

    def _get_locked(self, decision_id: int) -> Decision:
        """A decision, locked."""
        decision = self.repo.get_locked(decision_id)
        if decision is None:
            raise NotFoundError(
                "Decision not found", resource_type="Decision", resource_id=decision_id
            )
        return decision

    @staticmethod
    def _check_editable(decision: Decision, change: DecisionChange) -> None:
        """Refuse what an edit may not change in a decision as it is now."""
        if decision.closed_at is None:
            if decision.ends_at <= now_utc():
                raise ValidationError("The vote is over.", code="DECISION_CLOSED")
            if change.votes is not None or change.reason is not None:
                raise ValidationError("The vote is still open.", code="DECISION_OPEN")
            if change.ends_at is not None and change.ends_at != decision.ends_at:
                _check_end(change.ends_at)
            return
        if decision.outcome == DECISION_CANCELLED:
            raise ValidationError("A cancelled vote is not corrected.", code="DECISION_CANCELLED")
        fields = (change.subject, change.detail, change.link, change.ends_at)
        if change.reset_votes or any(value is not None for value in fields):
            raise ValidationError(
                "Only the votes of a closed vote change.", code="DECISION_CLOSED"
            )

    @staticmethod
    def _apply(decision: Decision, wanted: dict) -> list[dict]:
        """Set the fields that change; what each was and became."""
        changes = []
        for field, value in wanted.items():
            before = getattr(decision, field)
            if before != value:
                changes.append(
                    {"field": field, "before": _stored(before), "after": _stored(value)}
                )
                setattr(decision, field, value)
        return changes

    @staticmethod
    def _recount(decision: Decision) -> list[dict]:
        """Count a closed decision again after its votes were corrected."""
        outcome = decision_outcome(decision.votes, decision.majority, decision.min_votes)
        return DecisionService._apply(decision, {"outcome": outcome})

    def _correct_votes(
        self, decision: Decision, wanted: dict[str, str] | None
    ) -> list[DecisionEditVote]:
        """Make a closed decision's known votes the wanted ones; the votes corrected."""
        if wanted is None:
            return []
        if any(choice not in DECISION_CHOICES for choice in wanted.values()):
            raise ValidationError("Unknown choice.", field="votes")
        current = {vote.user_id: vote for vote in decision.votes if vote.user_id}
        added = wanted.keys() - current.keys()
        # A vote added is an admin's: those QuestMaster last saw with the role, as the page lists.
        if len(UserRepository().admin_ids(list(added))) < len(added):
            raise ValidationError("Only an admin's vote can be added.", field="votes")
        corrected = []
        for user_id, vote in current.items():
            after = wanted.get(user_id)
            if after != vote.choice:
                corrected.append(
                    DecisionEditVote(user_id=user_id, before=vote.choice, after=after)
                )
                if after is None:
                    decision.votes.remove(vote)
                else:
                    vote.choice = after
        for user_id in sorted(added):
            decision.votes.append(DecisionVote(user_id=user_id, choice=wanted[user_id]))
            corrected.append(DecisionEditVote(user_id=user_id, before=None, after=wanted[user_id]))
        return corrected

    def _open(self, decision_id: int) -> Decision:
        """A decision one may still act on, locked."""
        decision = self._get_locked(decision_id)
        if decision.closed_at is not None or decision.ends_at <= now_utc():
            raise ValidationError("The vote is over.", code="DECISION_CLOSED")
        return decision

    def _count(self, decision: Decision) -> None:
        """Close a decision on its votes, the result to be posted."""
        decision.outcome, decision.closed_at = (
            decision_outcome(decision.votes, decision.majority, decision.min_votes),
            now_utc(),
        )
        self._sync(decision)
        self.outbox.enqueue(ANNOUNCE_DECISION_TASK, {"decision_id": decision.id})
        logger.info(f"Decision {decision.id} closed: {decision.outcome}")

    def _sync(self, decision: Decision) -> None:
        self.outbox.enqueue(SYNC_DECISION_TASK, {"decision_id": decision.id})
