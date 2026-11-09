"""Tests for the public site's French date filters."""

from datetime import datetime, timezone

from vitrine.filters import date_fr, jour_court, mois_court, numero_jour

# 2026-03-01 07:05 UTC = Sunday 1 March 2026, 08:05 in Paris (UTC+1).
WINTER = datetime(2026, 3, 1, 7, 5, tzinfo=timezone.utc)
# 2026-08-15 18:00 UTC = Saturday 15 August 2026, 20:00 in Paris (UTC+2).
SUMMER = datetime(2026, 8, 15, 18, 0, tzinfo=timezone.utc)


def test_date_fr():
    assert date_fr(WINTER) == "1 mars 2026"
    assert date_fr(SUMMER) == "15 août 2026"
    assert date_fr(None) == ""


def test_jour_court_uses_paris_time():
    assert jour_court(WINTER) == "Dim. 8 h 05"
    assert jour_court(SUMMER) == "Sam. 20 h"
    assert jour_court(None) == ""


def test_numero_jour_and_mois_court():
    assert numero_jour(WINTER) == "01"
    assert mois_court(SUMMER) == "août"
    assert numero_jour(None) == ""
    assert mois_court(None) == ""


def test_naive_dates_are_read_as_utc():
    assert jour_court(datetime(2026, 8, 15, 18, 0)) == "Sam. 20 h"
