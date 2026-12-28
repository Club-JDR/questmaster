"""Statistics periods: validate a period key and resolve it to a time window.

A period is one of ``STATS_PERIODS`` (``month``, ``quarter``, ``year``, ``all``).
Windows are Europe/Paris calendar aligned, matching the "Rythme" chart buckets:
``month`` is the current calendar month, ``quarter`` the current month and the 2
before it, ``year`` the current month and the 11 before it, ``all`` has no bounds. A session belongs to a period when its start falls in
the window.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from dateutil.relativedelta import relativedelta

from config.constants import (
    DASHBOARD_RYTHME_MONTHS,
    STATS_PERIOD_ALL,
    STATS_PERIOD_DEFAULT,
    STATS_PERIOD_MONTH,
    STATS_PERIOD_QUARTER,
    STATS_PERIOD_YEAR,
    STATS_PERIODS,
    STATS_QUARTER_MONTHS,
    STATS_YEAR_MAX,
    STATS_YEAR_MIN,
)
from core.exceptions import ValidationError
from core.utils.dates import strftime_fr
from core.utils.timezone import APP_TIMEZONE, now_utc, to_local


@dataclass(frozen=True)
class StatsPeriod:
    """A resolved statistics period.

    Attributes:
        key: Period key (one of ``STATS_PERIODS``).
        start: Inclusive window start (aware, Europe/Paris), None for ``all``.
        end: Exclusive window end (aware, Europe/Paris), None for ``all``.
        bucket: Granularity of the activity chart: ``day``, ``month`` or ``year``.
        description: French phrase describing the window, e.g. "en novembre 2026".
    """

    key: str
    start: datetime | None
    end: datetime | None
    bucket: str
    description: str

    @property
    def bounded(self) -> bool:
        """Whether the period is a time window (False for ``all``)."""
        return self.start is not None

    def contains(self, moment: datetime) -> bool:
        """Whether an (aware) moment falls in the window.

        Args:
            moment: Aware datetime, e.g. a session start.

        Returns:
            True when inside ``[start, end)``; always True for ``all``.
        """
        if not self.bounded:
            return True
        return self.start <= moment < self.end


def validate_period(value: str | None) -> str:
    """Validate a period key from user input, defaulting when absent.

    Args:
        value: Raw value (query string), or None/empty.

    Returns:
        A key from ``STATS_PERIODS`` (``STATS_PERIOD_DEFAULT`` when absent).

    Raises:
        ValidationError: If the value is not a known period.
    """
    if not value:
        return STATS_PERIOD_DEFAULT
    if value not in STATS_PERIODS:
        raise ValidationError(
            "Unknown statistics period.",
            field="period",
            details={"value": value, "allowed": list(STATS_PERIODS)},
        )
    return value


def resolve_period(
    key: str,
    now: datetime | None = None,
    *,
    year: int | None = None,
    month: int | None = None,
) -> StatsPeriod:
    """Resolve a period key to its time window.

    Args:
        key: Period key (one of ``STATS_PERIODS``).
        now: Reference time (defaults to now); windows are relative to it.
        year: With ``month`` and ``key="month"``: that calendar month instead of
            the current one (kept for the API's ``year``/``month`` parameters).
        month: See ``year``.

    Returns:
        The resolved StatsPeriod.

    Raises:
        ValidationError: If the key is unknown, or year/month are invalid.
    """
    validate_period(key)
    if key == STATS_PERIOD_ALL:
        return StatsPeriod(key, None, None, "year", "depuis le début")

    if year is not None or month is not None:
        if key != STATS_PERIOD_MONTH or year is None or month is None or not 1 <= month <= 12:
            raise ValidationError(
                "A specific month needs period=month, a year and a month (1-12).",
                field="month",
                details={"year": year, "month": month},
            )
        if not STATS_YEAR_MIN <= year <= STATS_YEAR_MAX:
            raise ValidationError(
                f"Year must be between {STATS_YEAR_MIN} and {STATS_YEAR_MAX}.",
                field="year",
                details={"year": year},
            )
        month_start = datetime(year, month, 1, tzinfo=APP_TIMEZONE)
    else:
        local_now = to_local(now or now_utc())
        month_start = local_now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    end = month_start + relativedelta(months=1)
    if key == STATS_PERIOD_MONTH:
        return StatsPeriod(key, month_start, end, "day", "en " + strftime_fr(month_start, "%B %Y"))
    if key == STATS_PERIOD_QUARTER:
        start = month_start - relativedelta(months=STATS_QUARTER_MONTHS - 1)
        return StatsPeriod(key, start, end, "month", "sur les 3 derniers mois")
    if key == STATS_PERIOD_YEAR:
        start = month_start - relativedelta(months=DASHBOARD_RYTHME_MONTHS - 1)
        return StatsPeriod(key, start, end, "month", "sur les 12 derniers mois")
    raise AssertionError(f"Unhandled statistics period: {key}")  # pragma: no cover
