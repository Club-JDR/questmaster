"""French date formatting, independent of the process locale (Flask-free).

The dev machine and the Docker images (Alpine/musl, which has no locale
support) do not share a locale, so day and month names are spelled out here
instead of relying on ``locale.setlocale`` + ``strftime("%a")``.
"""

from datetime import datetime

from core.utils.timezone import to_local

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
JOURS_ABREGES = ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim.")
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
MOIS_ABREGES = (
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


def strftime_fr(value: datetime, fmt: str) -> str:
    """Format a datetime like ``strftime``, with French day and month names.

    ``%a``, ``%A``, ``%b`` and ``%B`` give the French names (``sam.``,
    ``samedi``, ``nov.``, ``novembre``) whatever the process locale; every
    other directive is passed to ``strftime`` unchanged. No time zone
    conversion is done.

    Args:
        value: Datetime (or date) to format.
        fmt: ``strftime`` format string.

    Returns:
        The formatted string.
    """
    names = {
        "a": JOURS_ABREGES[value.weekday()],
        "A": JOURS[value.weekday()],
        "b": MOIS_ABREGES[value.month - 1],
        "B": MOIS[value.month - 1],
    }
    pieces = []
    i = 0
    while i < len(fmt):
        if fmt[i] == "%" and i + 1 < len(fmt):
            directive = fmt[i + 1]
            if directive in names:
                # Escape "%" in names (none today) so strftime keeps them verbatim.
                pieces.append(names[directive].replace("%", "%%"))
            else:
                pieces.append(fmt[i : i + 2])
            i += 2
        else:
            pieces.append(fmt[i])
            i += 1
    return value.strftime("".join(pieces))


def format_local_fr(value: datetime, fmt: str) -> str:
    """Format a stored datetime in the club's time zone, with French names.

    Args:
        value: Datetime to format (naive values are read as UTC, like the DB).
        fmt: ``strftime`` format string.

    Returns:
        The formatted string, in Europe/Paris wall-clock time.
    """
    return strftime_fr(to_local(value), fmt)
