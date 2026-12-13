"""Tests for the locale-independent French date helpers."""

from datetime import date, datetime, timezone

from core.utils.dates import strftime_fr
from core.utils.timezone import format_human, format_local


def test_strftime_fr_names():
    value = datetime(2026, 2, 2, 9, 5)  # a Monday
    assert strftime_fr(value, "%a %A %b %B") == "lun. lundi févr. février"


def test_strftime_fr_keeps_other_directives_and_literal_percent():
    value = datetime(2026, 12, 31, 23, 59)
    assert strftime_fr(value, "%d/%m/%Y %Hh%M 100%%") == "31/12/2026 23h59 100%"


def test_strftime_fr_accepts_dates():
    assert strftime_fr(date(2026, 8, 15), "%A %d %B %Y") == "samedi 15 août 2026"


def test_format_local_ignores_process_locale():
    # Python never applies LC_ALL: plain strftime gave "Thu" in 2.0.
    value = datetime(2027, 1, 7, 19, 30, tzinfo=timezone.utc)
    assert format_local(value, "%a %d/%m") == "jeu. 07/01"


def test_format_human_gives_discord_french_days():
    # Was "Sun 13/12 - 20h00" after 2.0; 1.x wrote "Dim".
    assert format_human(datetime(2026, 12, 13, 19, 0, tzinfo=timezone.utc)) == "Dim 13/12 - 20h00"
    assert format_human(datetime(2026, 12, 19, 13, 0, tzinfo=timezone.utc)) == "Sam 19/12 - 14h00"
    # Summer time: UTC+2.
    assert format_human(datetime(2026, 7, 7, 18, 30, tzinfo=timezone.utc)) == "Mar 07/07 - 20h30"
