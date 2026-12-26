"""Members' age brackets, and the welcome of a new member (``/accueillir``).

Never an exact age nor a birth date: 15-17 or 18 and over, read from the presentation by
whoever welcomes the member. An adult may give a finer bracket themselves, and show it on
their profile. A minor's is never shown.

Nobody enters or leaves 15-17 by themselves: saying so only gives the admins a task. The
« téléphone rouge » tells its readers who the minors are, so it opens once the staff has checked.

A bracket never goes in a log, an outbox payload or ``User.to_dict``: only ``seen_by`` and
the member's own page give it, and the club statistics count it.
"""

import logging
from dataclasses import dataclass
from datetime import datetime

from config.constants import (
    AGE_BRACKET_ADULT,
    AGE_BRACKET_LABELS,
    AGE_BRACKET_MINOR,
    AGE_BRACKET_RECHECK,
    AGE_BRACKETS_ADULT,
    AGE_BRACKETS_WELCOME,
    MEMBER_STATS_MIN,
)
from core.exceptions import UnauthorizedError, ValidationError
from core.extensions import db
from core.models import User
from core.permissions import MEMBER_WELCOME
from core.repositories.user import UserRepository
from core.services.discord_outbox import DiscordOutboxService
from core.services.todo import TodoService
from core.utils.logger import sanitize_log_value
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SeenAgeBracket:
    """A member's bracket as one viewer sees it.

    Attributes:
        bracket: One of ``AGE_BRACKET_LABELS`` (None: unknown).
        shown: Whether the member shows it on their profile.
        set_at: When it was last given or confirmed.
        pending: They said they are 15-17, or no longer, and the admins have not answered
            yet (told to the member only).
    """

    bracket: str | None
    shown: bool
    set_at: datetime | None
    pending: bool = False


class AgeBracketService:
    """Record, show and count the members' age brackets."""

    def __init__(self, repository=None, outbox=None, todos=None):
        self.repo = repository or UserRepository()
        self.outbox = outbox or DiscordOutboxService()
        self.todos = todos or TodoService()

    def get(self, user_id: str) -> SeenAgeBracket:
        """A member's bracket, in full: for themselves.

        Args:
            user_id: The member.

        Returns:
            Their bracket.

        Raises:
            NotFoundError: If the member does not exist.
        """
        user = self.repo.get_by_id_or_404(user_id)
        return self._in_full(user, pending=self.todos.open_age_request(user_id) is not None)

    def seen_by(self, user: User, viewer: User) -> SeenAgeBracket | None:
        """A member's bracket as a viewer may see it.

        In full for the member, the admins, and everyone once the member shows it; only
        15-17 or 18 and over for the holders of ``member.welcome``.

        Args:
            user: The member.
            viewer: Who looks, with live roles and permissions.

        Returns:
            The bracket, or None when it is not theirs to see.
        """
        seen = self._in_full(user)
        if user.id == viewer.id or viewer.is_admin or seen.shown:
            return seen
        if not viewer.has_permission(MEMBER_WELCOME):
            return None
        coarse = AGE_BRACKET_ADULT if seen.bracket in AGE_BRACKETS_ADULT else seen.bracket
        return SeenAgeBracket(coarse, False, seen.set_at)

    def update_own(self, user_id: str, bracket: str | None, shown: bool) -> SeenAgeBracket:
        """Change one's own bracket, and whether the profile shows it.

        Entering 15-17, or leaving it, is not recorded: the admins get a task, and opening
        or closing the « téléphone rouge » is up to them.

        Args:
            user_id: The member.
            bracket: The new bracket (18 and over for a 15-17); None leaves an unknown one
                unknown.
            shown: Whether their profile shows it (never without a bracket).

        Returns:
            The bracket as saved.

        Raises:
            NotFoundError: If the member does not exist.
            UnauthorizedError: They wait for the admins (``AGE_BRACKET_PENDING``).
            ValidationError: Not a bracket they may give, or a known one removed.
        """
        user = self._locked(user_id)
        if self.todos.open_age_request(user_id):
            raise UnauthorizedError(
                "The admins are checking this age bracket.",
                code="AGE_BRACKET_PENDING",
                action="update_age_bracket",
            )
        minor = user.age_bracket == AGE_BRACKET_MINOR
        allowed = AGE_BRACKETS_WELCOME if minor else AGE_BRACKET_LABELS
        if bracket not in allowed and (bracket or user.age_bracket):
            raise ValidationError("Unknown age bracket.", field="bracket")
        if minor != (bracket == AGE_BRACKET_MINOR):
            return self._ask_staff(user, bracket)
        if bracket != user.age_bracket:
            user.age_bracket = bracket
            user.age_bracket_set_at = now_utc()
        user.age_bracket_shown = bool(shown and bracket and not minor)
        db.session.commit()
        logger.info(f"User {sanitize_log_value(user_id)} updated their optional profile facts")
        return self._in_full(user)

    def set_by_staff(self, user_id: str, bracket: str, actor_id: str) -> SeenAgeBracket:
        """Record or confirm a member's bracket; the « téléphone rouge » follows.

        Args:
            user_id: The member.
            bracket: 15-17, or 18 and over (a finer one given by the member is then kept).
            actor_id: Who does it, an admin or a holder of ``member.welcome``.

        Returns:
            The bracket as saved.

        Raises:
            NotFoundError: If the member does not exist.
            UnauthorizedError: Someone changing their own (``OWN_AGE_BRACKET``).
            ValidationError: If the bracket is neither of the two.
        """
        user = self._record(user_id, bracket, actor_id)
        self.outbox.enqueue_member_access(user_id, player_role=False)
        db.session.commit()
        self._log_staff(user_id, "age bracket recorded", actor_id)
        return self._in_full(user)

    def welcome(self, user_id: str, bracket: str, actor_id: str) -> None:
        """Let a new member in: their bracket, the player role, the « téléphone rouge » if 15-17.

        Nothing is posted: whoever welcomes them writes to them. Run again, it changes
        nothing more on Discord.

        Args:
            user_id: The member, whose account exists.
            bracket: 15-17, or 18 and over.
            actor_id: Who welcomes them.

        Raises:
            NotFoundError: If the member does not exist.
            UnauthorizedError: Someone welcoming themselves (``OWN_AGE_BRACKET``).
            ValidationError: If the bracket is neither of the two.
        """
        self._record(user_id, bracket, actor_id)
        self.outbox.enqueue_member_access(user_id, player_role=True)
        db.session.commit()
        self._log_staff(user_id, "welcomed", actor_id)

    def club_counts(self) -> list[dict]:
        """How many current members each bracket has, the small ones left out.

        Returns:
            ``bracket``, ``label`` and ``n`` each, youngest first. No total: it would give
            away a bracket left out.
        """
        counts = self.repo.count_by_age_bracket()
        return [
            {"bracket": bracket, "label": label, "n": counts[bracket]}
            for bracket, label in AGE_BRACKET_LABELS.items()
            if counts.get(bracket, 0) >= MEMBER_STATS_MIN
        ]

    def ask_about_minors(self) -> int:
        """Once a year, give the admins a task: who, in 15-17 for over a year, turned 18?

        Returns:
            How many members the new task is about (0: no task).
        """
        names = self.repo.find_names_in_age_bracket(
            AGE_BRACKET_MINOR, before=now_utc() - AGE_BRACKET_RECHECK
        )
        if not names or self.todos.add_age_check(names) is None:
            return 0
        db.session.commit()
        return len(names)

    # -- Helpers --------------------------------------------------------------

    @staticmethod
    def _in_full(user: User, pending: bool = False) -> SeenAgeBracket:
        shown = user.age_bracket_shown and user.age_bracket in AGE_BRACKETS_ADULT
        return SeenAgeBracket(user.age_bracket, bool(shown), user.age_bracket_set_at, pending)

    def _locked(self, user_id: str) -> User:
        """The member, their row locked until the commit."""
        self.repo.get_by_id_or_404(user_id)
        return self.repo.get_for_update(user_id)

    def _ask_staff(self, user: User, bracket: str) -> SeenAgeBracket:
        """Give the admins the task of checking a member entering or leaving 15-17."""
        user.age_bracket_shown = False
        self.todos.add_age_request(user, bracket)
        db.session.commit()
        logger.info(f"User {sanitize_log_value(user.id)} updated their optional profile facts")
        return self._in_full(user, pending=True)

    def _record(self, user_id: str, bracket: str, actor_id: str) -> User:
        """Set the bracket the staff gives (no commit)."""
        if bracket not in AGE_BRACKETS_WELCOME:
            raise ValidationError("Unknown age bracket.", field="bracket")
        if user_id == actor_id:
            raise UnauthorizedError(
                "Someone else records your age bracket.",
                code="OWN_AGE_BRACKET",
                action="set_age_bracket",
            )
        user = self._locked(user_id)
        if bracket == AGE_BRACKET_MINOR:
            user.age_bracket_shown = False
        if bracket == AGE_BRACKET_MINOR or user.age_bracket not in AGE_BRACKETS_ADULT:
            user.age_bracket = bracket
        # Confirming 15-17 counts: the admins are asked again a year later.
        user.age_bracket_set_at = now_utc()
        self.todos.finish_age_request(user_id, actor_id)
        return user

    @staticmethod
    def _log_staff(user_id: str, what: str, actor_id: str) -> None:
        logger.info(
            f"User {sanitize_log_value(user_id)}: {what} by user {sanitize_log_value(actor_id)}"
        )
