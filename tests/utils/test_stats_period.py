"""Tests for statistics period validation and resolution."""

from datetime import datetime, timezone

import pytest

from config.constants import STATS_PERIOD_DEFAULT
from core.exceptions import ValidationError
from core.utils.stats_period import resolve_period, validate_period
from core.utils.timezone import APP_TIMEZONE

# 30 Nov 2026 23:30 UTC is already 1 Dec 00:30 in Paris.
LATE_NOVEMBER_UTC = datetime(2026, 11, 30, 23, 30, tzinfo=timezone.utc)


class TestValidatePeriod:
    @pytest.mark.parametrize("value", [None, ""])
    def test_absent_value_gives_the_default(self, value):
        assert validate_period(value) == STATS_PERIOD_DEFAULT

    @pytest.mark.parametrize("value", ["month", "quarter", "year", "all"])
    def test_known_periods_pass(self, value):
        assert validate_period(value) == value

    def test_unknown_period_is_rejected(self):
        with pytest.raises(ValidationError) as exc:
            validate_period("week")
        assert exc.value.field == "period"


class TestResolvePeriod:
    def test_month_is_the_paris_calendar_month(self):
        period = resolve_period("month", LATE_NOVEMBER_UTC)

        assert period.start == datetime(2026, 12, 1, tzinfo=APP_TIMEZONE)
        assert period.end == datetime(2027, 1, 1, tzinfo=APP_TIMEZONE)
        assert period.bucket == "day"
        assert period.description == "en décembre 2026"

    def test_quarter_is_the_current_month_and_the_2_before(self):
        period = resolve_period("quarter", LATE_NOVEMBER_UTC)

        assert period.start == datetime(2026, 10, 1, tzinfo=APP_TIMEZONE)
        assert period.end == datetime(2027, 1, 1, tzinfo=APP_TIMEZONE)
        assert period.bucket == "month"
        assert period.description == "sur les 3 derniers mois"

    def test_quarter_crosses_the_new_year(self):
        period = resolve_period("quarter", datetime(2027, 2, 10, tzinfo=timezone.utc))

        assert period.start == datetime(2026, 12, 1, tzinfo=APP_TIMEZONE)
        assert period.end == datetime(2027, 3, 1, tzinfo=APP_TIMEZONE)

    def test_year_is_the_current_month_and_the_11_before(self):
        period = resolve_period("year", LATE_NOVEMBER_UTC)

        assert period.start == datetime(2026, 1, 1, tzinfo=APP_TIMEZONE)
        assert period.end == datetime(2027, 1, 1, tzinfo=APP_TIMEZONE)
        assert period.bucket == "month"

    def test_all_is_unbounded(self):
        period = resolve_period("all", LATE_NOVEMBER_UTC)

        assert not period.bounded
        assert period.contains(datetime(1990, 1, 1, tzinfo=timezone.utc))
        assert period.bucket == "year"

    def test_explicit_month(self):
        period = resolve_period("month", year=2025, month=2)

        assert period.start == datetime(2025, 2, 1, tzinfo=APP_TIMEZONE)
        assert period.end == datetime(2025, 3, 1, tzinfo=APP_TIMEZONE)

    @pytest.mark.parametrize(
        ("key", "year", "month"),
        [
            ("year", 2025, 2),
            ("quarter", 2025, 2),
            ("month", 2025, None),
            ("month", None, 2),
            ("month", 2025, 13),
        ],
    )
    def test_explicit_month_needs_period_month_and_both_values(self, key, year, month):
        with pytest.raises(ValidationError):
            resolve_period(key, year=year, month=month)

    def test_window_is_start_inclusive_end_exclusive(self):
        period = resolve_period("month", year=2026, month=1)

        assert period.contains(datetime(2026, 1, 1, tzinfo=APP_TIMEZONE))
        assert not period.contains(datetime(2026, 2, 1, tzinfo=APP_TIMEZONE))
        # 31 Jan 22:30 UTC is 23:30 in Paris: still January.
        assert period.contains(datetime(2026, 1, 31, 22, 30, tzinfo=timezone.utc))
        # 31 Jan 23:30 UTC is 1 Feb 00:30 in Paris: February.
        assert not period.contains(datetime(2026, 1, 31, 23, 30, tzinfo=timezone.utc))
