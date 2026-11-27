"""A member's player preferences: systems, ambiences, VTTs and availability.

They feed the games list's "fits me" filter (``?fit=``). The systems are the
member's player ``UserSystemInterest`` rows, the ones the system page shows
(so a GM still sees who would play it); the rest lives on
``User.player_preferences``.
"""

import logging
from datetime import time

from config.constants import (
    AMBIENCES,
    AVAILABILITY_WINDOWS_PER_DAY,
    FIT_AMBIENCES,
    FIT_AVAILABILITY,
    FIT_SYSTEMS,
    FIT_VTTS,
    SYSTEM_INTEREST_ROLE_PLAYER,
)
from core.exceptions import ValidationError
from core.extensions import db
from core.models import UserSystemInterest
from core.repositories.system import SystemRepository
from core.repositories.user import UserRepository
from core.repositories.user_system_interest import UserSystemInterestRepository
from core.repositories.vtt import VttRepository
from core.utils.logger import sanitize_log_value

logger = logging.getLogger(__name__)

WEEKDAYS = range(1, 8)
#: A window's end when none is given.
MIDNIGHT = "00:00"


def _minutes(window: tuple[int, str, str]) -> tuple[int, int]:
    """A window's start and end as minutes from its day's midnight (past midnight: + 24 h)."""
    _day, start, end = window
    begin = int(start[:2]) * 60 + int(start[3:])
    finish = int(end[:2]) * 60 + int(end[3:])
    return begin, finish if finish > begin else finish + 24 * 60


def _overlap(first: tuple[int, str, str], second: tuple[int, str, str]) -> bool:
    """Whether two windows of the same day overlap (touching ends do not)."""
    (start_a, end_a), (start_b, end_b) = _minutes(first), _minutes(second)
    return start_a < end_b and start_b < end_a


def _hhmm(value) -> str | None:
    """A time of day as ``HH:MM`` (seconds dropped), or None when it reads as none."""
    if not isinstance(value, str):
        return None
    try:
        return time.fromisoformat(value).strftime("%H:%M")
    except ValueError:
        return None


class PlayerPreferenceService:
    """Read and replace a member's player preferences, and turn them into list filters."""

    def __init__(
        self,
        user_repository: UserRepository | None = None,
        interest_repository: UserSystemInterestRepository | None = None,
        system_repository: SystemRepository | None = None,
        vtt_repository: VttRepository | None = None,
    ):
        self.users = user_repository or UserRepository()
        self.interests = interest_repository or UserSystemInterestRepository()
        self.systems = system_repository or SystemRepository()
        self.vtts = vtt_repository or VttRepository()

    def get(self, user_id: str) -> dict:
        """A member's player preferences.

        Args:
            user_id: Discord user ID.

        Returns:
            ``{"system_ids", "ambiences", "vtt_ids", "availability"}``, the
            availability as ``[{"weekday", "start", "end"}]`` windows (ISO
            weekday, 1 = Monday; ``HH:MM`` in Europe/Paris, an end at or before
            the start past midnight).

        Raises:
            NotFoundError: If the user does not exist.
        """
        stored = self.users.get_by_id_or_404(user_id).player_preferences or {}
        interests = self.interests.list_by_user_and_role(user_id, SYSTEM_INTEREST_ROLE_PLAYER)
        return {
            "system_ids": [interest.system_id for interest in interests],
            "ambiences": list(stored.get("ambiences", [])),
            "vtt_ids": list(stored.get("vtt_ids", [])),
            # Windows only: an entry of another shape (an earlier draft's slots) is dropped.
            "availability": [
                dict(window) for window in stored.get("availability", []) if "start" in window
            ],
        }

    def update(self, user_id: str, data: dict) -> dict:
        """Replace a member's player preferences (a key left out is emptied).

        A system left out loses the member's player interest (its note goes
        with it); one already declared keeps its note.

        Args:
            user_id: Discord user ID.
            data: ``system_ids``, ``ambiences``, ``vtt_ids`` and ``availability``
                (``[{"weekday", "start", "end"}]``), each optional.

        Returns:
            The preferences as saved (see :meth:`get`).

        Raises:
            ValidationError: If a system or a VTT does not exist, an ambience
                is unknown, or a window is malformed or one too many for its day.
            NotFoundError: If the user does not exist.
        """
        user = self.users.get_by_id_or_404(user_id)
        system_ids = self._known_ids(data.get("system_ids"), self.systems, "system_ids")
        vtt_ids = self._known_ids(data.get("vtt_ids"), self.vtts, "vtt_ids")
        ambiences = self._ambiences(data.get("ambiences"))
        availability = self._availability(data.get("availability"))
        self._replace_player_systems(user_id, system_ids)
        user.player_preferences = {
            "ambiences": ambiences,
            "vtt_ids": vtt_ids,
            "availability": availability,
        }
        db.session.commit()
        logger.info(f"User {sanitize_log_value(user_id)} updated their player preferences")
        return self.get(user_id)

    def fit_filter(self, user_id: str, criteria: list[str]) -> dict:
        """The games list filter matching some of a member's preferences.

        A criterion the member left empty filters nothing, except the
        availability: the member's own sessions still rule out the games
        that clash with them.

        Args:
            user_id: Discord user ID.
            criteria: Some of ``FIT_CRITERIA``.

        Returns:
            ``{"user_id", "system_ids", "ambiences", "vtt_ids", "availability"}``
            for ``GameRepository.search``'s ``fit``: a key is there only when
            its criterion is asked and, but for the availability, set.

        Raises:
            NotFoundError: If the user does not exist.
        """
        preferences = self.get(user_id)
        fit: dict = {"user_id": user_id}
        for criterion, key in (
            (FIT_SYSTEMS, "system_ids"),
            (FIT_AMBIENCES, "ambiences"),
            (FIT_VTTS, "vtt_ids"),
        ):
            if criterion in criteria and preferences[key]:
                fit[key] = preferences[key]
        if FIT_AVAILABILITY in criteria:
            fit["availability"] = preferences["availability"]
        return fit

    @staticmethod
    def _known_ids(values, repository, field: str) -> list[int]:
        """Distinct, sorted IDs, each an existing row of the repository's model."""
        ids = sorted(set(values or []))
        if any(repository.get_by_id(item) is None for item in ids):
            raise ValidationError("Unknown ID.", field=field)
        return ids

    @staticmethod
    def _ambiences(values) -> list[str]:
        """Known ambiences, in ``AMBIENCES`` order."""
        picked = set(values or [])
        if picked - set(AMBIENCES):
            raise ValidationError("Unknown ambience.", field="ambiences")
        return [ambience for ambience in AMBIENCES if ambience in picked]

    @staticmethod
    def _availability(values) -> list[dict]:
        """Distinct ``{"weekday", "start", "end"}`` windows, by day then start.

        An ``end`` left out or empty is midnight (``00:00``).
        """
        windows = set()
        for value in values or []:
            weekday, start = value.get("weekday"), _hhmm(value.get("start"))
            end = _hhmm(value.get("end") or MIDNIGHT)
            if weekday not in WEEKDAYS or start is None or end is None or end == start:
                raise ValidationError(
                    "A window is a weekday (1 to 7), an HH:MM start and a different HH:MM end"
                    " (midnight when left out).",
                    field="availability",
                )
            windows.add((weekday, start, end))
        ordered = sorted(windows)
        for weekday in WEEKDAYS:
            day = [window for window in ordered if window[0] == weekday]
            if len(day) > AVAILABILITY_WINDOWS_PER_DAY:
                raise ValidationError(
                    f"At most {AVAILABILITY_WINDOWS_PER_DAY} windows a day.", field="availability"
                )
            if any(_overlap(a, b) for i, a in enumerate(day) for b in day[i + 1 :]):
                raise ValidationError(
                    "The windows of a day must not overlap.",
                    field="availability",
                    code="AVAILABILITY_OVERLAP",
                )
        return [{"weekday": day, "start": start, "end": end} for day, start, end in ordered]

    def _replace_player_systems(self, user_id: str, system_ids: list[int]) -> None:
        """Make the member's player interests these systems (no commit)."""
        current = {
            interest.system_id: interest
            for interest in self.interests.list_by_user_and_role(
                user_id, SYSTEM_INTEREST_ROLE_PLAYER
            )
        }
        for system_id, interest in current.items():
            if system_id not in system_ids:
                self.interests.delete(interest)
        for system_id in system_ids:
            if system_id not in current:
                self.interests.add(
                    UserSystemInterest(
                        user_id=user_id, system_id=system_id, role=SYSTEM_INTEREST_ROLE_PLAYER
                    )
                )
