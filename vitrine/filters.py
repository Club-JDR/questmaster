"""French date formatting for the public site templates.

Independent of the process locale (the dev machine and the Docker image may
not share one): day and month names are spelled out here, and every date is
shown in the club's time zone.
"""

from datetime import datetime

from core.utils.timezone import to_local

JOURS_COURTS = ("Lun.", "Mar.", "Mer.", "Jeu.", "Ven.", "Sam.", "Dim.")
MOIS = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)
MOIS_COURTS = (
    "janv.",
    "févr.",
    "mars",
    "avr.",
    "mai",
    "juin",
    "juil.",
    "août",
    "sept.",
    "oct.",
    "nov.",
    "déc.",
)


def date_fr(value: datetime | None) -> str:
    """Format a date as "2 septembre 2026".

    Args:
        value: Date to format (naive values are read as UTC, like the DB).

    Returns:
        The formatted date, or an empty string for None.
    """
    if value is None:
        return ""
    local = to_local(value)
    return f"{local.day} {MOIS[local.month - 1]} {local.year}"


def jour_court(value: datetime | None) -> str:
    """Format a date as a short weekday and time, e.g. "Sam. 20 h 30".

    Args:
        value: Date to format (naive values are read as UTC, like the DB).

    Returns:
        The formatted day and time, or an empty string for None.
    """
    if value is None:
        return ""
    local = to_local(value)
    heure = f"{local.hour} h" if local.minute == 0 else f"{local.hour} h {local.minute:02d}"
    return f"{JOURS_COURTS[local.weekday()]} {heure}"


def numero_jour(value: datetime | None) -> str:
    """Return the two-digit day of the month of a date, e.g. "05".

    Args:
        value: Date to format (naive values are read as UTC, like the DB).

    Returns:
        The zero-padded day, or an empty string for None.
    """
    if value is None:
        return ""
    return f"{to_local(value).day:02d}"


def mois_court(value: datetime | None) -> str:
    """Return the abbreviated French month of a date, e.g. "nov.".

    Args:
        value: Date to format (naive values are read as UTC, like the DB).

    Returns:
        The abbreviated month, or an empty string for None.
    """
    if value is None:
        return ""
    return MOIS_COURTS[to_local(value).month - 1]
