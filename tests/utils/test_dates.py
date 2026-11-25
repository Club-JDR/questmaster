"""Tests for the locale-independent French date helpers."""

from datetime import date, datetime

from core.utils.dates import strftime_fr


def test_strftime_fr_names():
    value = datetime(2026, 2, 2, 9, 5)  # a Monday
    assert strftime_fr(value, "%a %A %b %B") == "lun. lundi févr. février"


def test_strftime_fr_keeps_other_directives_and_literal_percent():
    value = datetime(2026, 12, 31, 23, 59)
    assert strftime_fr(value, "%d/%m/%Y %Hh%M 100%%") == "31/12/2026 23h59 100%"


def test_strftime_fr_accepts_dates():
    assert strftime_fr(date(2026, 8, 15), "%A %d %B %Y") == "samedi 15 août 2026"
