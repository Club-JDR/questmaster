"""Shared scheduling helpers (time-window overlap checks, session durations)."""

import re
from datetime import datetime, timedelta

from core.exceptions import ValidationError

_DURATION_HM_RE = re.compile(r"(\d{1,2})h(\d{1,2})?", re.ASCII)
_DURATION_HOURS_RE = re.compile(r"\d{1,2}([.]\d+)?", re.ASCII)


def parse_duration(raw: str) -> timedelta:
    """Parse a typed duration such as ``3h``, ``2h30``, ``2.5`` or ``2,5``.

    The front previews the same forms (``front/qm/sessionForm.ts``); both are
    tested on ``tests/data/durations.json``.

    Args:
        raw: Typed duration (case and spaces ignored).

    Returns:
        The parsed duration.

    Raises:
        ValidationError: If the value matches no supported form (code
            ``INVALID_DURATION``).
    """
    cleaned = re.sub(r"\s", "", raw).lower().replace(",", ".")
    match = _DURATION_HM_RE.fullmatch(cleaned)
    if match:
        return timedelta(hours=int(match[1]), minutes=int(match[2] or 0))
    if _DURATION_HOURS_RE.fullmatch(cleaned):
        return timedelta(hours=float(cleaned))
    raise ValidationError(
        "Invalid duration, use e.g. 3h or 2h30.", field="duration", code="INVALID_DURATION"
    )


def resolve_session_end(
    start: datetime, end: datetime | None, duration: str | None, default: timedelta
) -> datetime:
    """Compute a session's end: an explicit end, else a duration, else the default one.

    Args:
        start: Session start.
        end: Explicit end, which wins over the duration.
        duration: Typed duration (see :func:`parse_duration`); blank means none.
        default: Duration used when neither is given.

    Returns:
        The session's end.

    Raises:
        ValidationError: If the duration is malformed.
    """
    if end is not None:
        return end
    if duration and duration.strip():
        return start + parse_duration(duration)
    return start + default


def intervals_overlap(
    a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime
) -> bool:
    """Check whether two half-open time intervals overlap.

    Touching endpoints do not count as an overlap (e.g. one session ending
    exactly when another starts is fine).

    Args:
        a_start: Start of the first interval.
        a_end: End of the first interval.
        b_start: Start of the second interval.
        b_end: End of the second interval.

    Returns:
        True if the intervals share any time, False otherwise.
    """
    return a_start < b_end and b_start < a_end
