"""Read-only stats and calendar endpoints for the QuestMaster API."""

from dateutil.parser import parse as parse_date
from flask import Blueprint, jsonify, request

from core.exceptions import ValidationError
from core.services.game_session import GameSessionService
from core.services.stats import StatsService
from core.utils.timezone import to_local, to_utc
from qm.api.auth import api_login_optional, api_login_required

stats_bp = Blueprint("api_stats", __name__)

# Service instances
session_service = GameSessionService()
stats_service = StatsService()

#: The club stats besides the breakdown, returned under ``overview``.
_OVERVIEW_KEYS = (
    "catalogue",
    "play",
    "type",
    "role",
    "top_systems",
    "top_vtts",
    "rythme",
    "restriction",
    "ages",
    "genders",
    "experiences",
)


@stats_bp.route("/stats/", methods=["GET"])
@api_login_optional
def get_stats():
    """Get the club statistics of a period.

    Query parameters:
        period: ``month`` (current calendar month), ``year`` (current month and
            the 11 before) or ``all`` (default).
        year: Legacy: with ``month``, that calendar month (implies ``period=month``).
        month: Legacy: see ``year``.

    Returns:
        JSON object with the period, session counts per type, per-system game
        lists (month periods only, else null), the GM leaderboard and the
        ``overview`` figures shown on the ``/stats/`` page.

    Raises:
        ValidationError: If the period, year or month is invalid (400).
    """
    year = request.args.get("year", type=int)
    month = request.args.get("month", type=int)
    period = request.args.get("period")
    if (year is not None or month is not None) and not period:
        period = "month"

    stats = stats_service.get_club_stats(period, year=year, month=month)
    breakdown = stats["breakdown"]
    return jsonify(
        {
            "period": stats["period"],
            "counts": breakdown["counts"],
            "oneshot_games": breakdown["oneshot_games"],
            "campaign_games": breakdown["campaign_games"],
            "gm_leaderboard": breakdown["gm_leaderboard"],
            "overview": {key: stats[key] for key in _OVERVIEW_KEYS},
        }
    )


@stats_bp.route("/stats/network/", methods=["GET"])
@api_login_required
def get_club_network():
    """Get who played with whom across the club (members only).

    Returns:
        JSON object with ``members`` and ``links`` (see
        ``StatsService.get_club_network``).
    """
    return jsonify(stats_service.get_club_network())


@stats_bp.route("/calendar/events/", methods=["GET"])
@api_login_optional
def get_calendar_events():
    """Get game sessions for a date range (calendar view).

    Query parameters:
        start: Range start (ISO date string, required).
        end: Range end (ISO date string, required).

    Returns:
        JSON array of calendar event objects.

    Raises:
        ValidationError: If start or end is missing or invalid, or the range is
            wider than ``CALENDAR_RANGE_MAX_DAYS`` (``RANGE_TOO_WIDE``).
    """
    start_str = request.args.get("start")
    end_str = request.args.get("end")

    if not start_str or not end_str:
        raise ValidationError(
            "Both 'start' and 'end' query parameters are required.",
            field="start,end",
        )

    try:
        # A date-only value (the common case) parses naive; treat it as
        # Europe/Paris wall time — the calendar's natural frame — before it's
        # used as a bound against the aware GameSession.start/end columns.
        start = to_utc(parse_date(start_str))
        end = to_utc(parse_date(end_str))
    except ValueError, TypeError, OverflowError:
        raise ValidationError(
            "Invalid date format. Use ISO 8601 (e.g. 2026-01-01).",
            field="start,end",
        )

    sessions = session_service.find_in_range(start, end)

    events = []
    for session in sessions:
        # Displayed (and midnight-crossing-capped) in Europe/Paris wall time —
        # a session stored as aware UTC can fall on a different calendar day
        # in UTC than the one it actually runs on locally.
        session_start = to_local(session.start).replace(tzinfo=None)
        session_end = to_local(session.end).replace(tzinfo=None)

        # If it crosses midnight, force the end to same day
        if session_end.date() > session_start.date():
            session_end = session_start.replace(hour=23, minute=59, second=59)

        events.append(
            {
                "id": session.id,
                "title": session.game.name,
                "start": session_start.isoformat(),
                "end": session_end.isoformat(),
                "color": "#4db06e" if session.game.type == "oneshot" else "#4c8edf",
                "type": session.game.type,
                "game_slug": session.game.slug,
            }
        )

    return jsonify(events)
