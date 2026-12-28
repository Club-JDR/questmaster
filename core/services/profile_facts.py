"""What members say of themselves on their profile: gender and experience of tabletop RPGs.

Both optional and private: nobody else reads one, admins included, unless the member shows it.
The club statistics count them. The age bracket has rules of its own (``age_bracket``).
"""

import logging
from dataclasses import dataclass

from config.constants import EXPERIENCE_LABELS, GENDER_LABELS, MEMBER_STATS_MIN
from core.exceptions import ValidationError
from core.extensions import db
from core.models import User
from core.repositories.user import UserRepository
from core.utils.logger import sanitize_log_value

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProfileFacts:
    """A member's gender and experience, as one viewer sees them.

    Attributes:
        gender: One of ``GENDER_LABELS`` (None: not given, or not shown).
        gender_shown: Whether the profile shows it.
        experience: Level of ``EXPERIENCE_LABELS`` (None: not given, or not shown).
        experience_shown: Whether the profile shows it.
    """

    gender: str | None = None
    gender_shown: bool = False
    experience: int | None = None
    experience_shown: bool = False


class ProfileFactsService:
    """Read, change and count what members say of themselves."""

    def __init__(self, repository=None):
        self.repo = repository or UserRepository()

    def get(self, user_id: str) -> ProfileFacts:
        """One's own facts, in full.

        Args:
            user_id: The member.

        Returns:
            Their facts.

        Raises:
            NotFoundError: If the member does not exist.
        """
        return self._in_full(self.repo.get_by_id_or_404(user_id))

    def seen_by(self, user: User, viewer_id: str) -> ProfileFacts:
        """A member's facts as a viewer sees them: their own, or the ones shown.

        Args:
            user: The member.
            viewer_id: Who looks.

        Returns:
            The facts, the hidden ones as if not given.
        """
        facts = self._in_full(user)
        if user.id == viewer_id:
            return facts
        return ProfileFacts(
            gender=facts.gender if facts.gender_shown else None,
            gender_shown=facts.gender_shown,
            experience=facts.experience if facts.experience_shown else None,
            experience_shown=facts.experience_shown,
        )

    @staticmethod
    def shown_experiences(users: list[User]) -> dict[str, int]:
        """The experience some members show on their profile (a game's roster).

        Args:
            users: The members.

        Returns:
            Level of ``EXPERIENCE_LABELS`` by member id, the ones not shown left out.
        """
        return {
            user.id: user.experience
            for user in users
            if user.experience_shown and user.experience is not None
        }

    def update(self, user_id: str, facts: ProfileFacts) -> ProfileFacts:
        """Replace one's own facts (None removes one).

        Args:
            user_id: The member.
            facts: The new ones; one not given is never shown.

        Returns:
            The facts as saved.

        Raises:
            NotFoundError: If the member does not exist.
            ValidationError: An unknown gender or level (``details.field``).
        """
        if facts.gender is not None and facts.gender not in GENDER_LABELS:
            raise ValidationError("Unknown gender.", field="gender")
        if facts.experience is not None and facts.experience not in EXPERIENCE_LABELS:
            raise ValidationError("Unknown level of experience.", field="experience")
        user = self.repo.get_by_id_or_404(user_id)
        user.gender = facts.gender
        user.gender_shown = facts.gender_shown and facts.gender is not None
        user.experience = facts.experience
        user.experience_shown = facts.experience_shown and facts.experience is not None
        db.session.commit()
        logger.info(f"User {sanitize_log_value(user_id)} updated their optional profile facts")
        return self._in_full(user)

    def club_counts(self) -> dict[str, list[dict]]:
        """How many current members gave each answer, the rare ones left out.

        Returns:
            ``genders`` and ``experiences``: ``key``, ``label`` and ``n`` each.
        """
        return {
            "genders": self._rows(GENDER_LABELS, self.repo.count_by_gender()),
            "experiences": self._rows(EXPERIENCE_LABELS, self.repo.count_by_experience()),
        }

    @staticmethod
    def _rows(labels: dict, counts: dict) -> list[dict]:
        return [
            {"key": str(key), "label": label, "n": counts[key]}
            for key, label in labels.items()
            if counts.get(key, 0) >= MEMBER_STATS_MIN
        ]

    @staticmethod
    def _in_full(user: User) -> ProfileFacts:
        return ProfileFacts(
            gender=user.gender,
            gender_shown=bool(user.gender_shown),
            experience=user.experience,
            experience_shown=bool(user.experience_shown),
        )
