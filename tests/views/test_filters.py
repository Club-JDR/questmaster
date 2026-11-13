import datetime
import locale

from qm.views.filters import format_datetime, hex_color, text_color


def test_format_datetime():
    """French names whatever the process locale; naive values are shown as is."""
    date = datetime.datetime(2000, 1, 1, 0, 1)
    assert format_datetime(date) == "sam. 01/01 - 00h01"
    assert format_datetime(date, "%A %d %B") == "samedi 01 janvier"


def test_format_datetime_ignores_process_locale():
    previous = locale.setlocale(locale.LC_TIME)
    try:
        locale.setlocale(locale.LC_TIME, "C")
        date = datetime.datetime(2026, 11, 14, 20, 30)
        assert format_datetime(date, "%a %d %b") == "sam. 14 nov."
    finally:
        locale.setlocale(locale.LC_TIME, previous)


def test_format_datetime_converts_aware_values_to_paris():
    utc = datetime.datetime(2026, 8, 15, 18, 0, tzinfo=datetime.UTC)
    assert format_datetime(utc, "%H:%M") == "20:00"
    assert format_datetime(utc.isoformat(), "%a %Hh%M") == "sam. 20h00"


def test_hex_color_int_input():
    # Basic integer
    assert hex_color(0x198754) == "#198754"
    assert hex_color(0x000000) == "#000000"
    assert hex_color(0xFFFFFF) == "#ffffff"
    # None returns None
    assert hex_color(None) is None
    # Small numbers are padded
    assert hex_color(0x1A2) == "#0001a2"


def test_text_color_with_dark_bg():
    # Very dark background -> white text
    assert text_color("#000000") == "white"
    assert text_color("#123456") == "white"


def test_text_color_with_light_bg():
    # Very light background -> black text
    assert text_color("#ffffff") == "black"
    assert text_color("#cccccc") == "black"


def test_text_color_invalid_input():
    # Invalid inputs -> default to black
    assert text_color(None) == "black"
    assert text_color("") == "black"
    assert text_color("123456") == "black"
