"""Statistics and calendar views."""

from flask import Blueprint, render_template, request

from config.constants import STATS_PERIOD_DEFAULT, STATS_PERIOD_LABELS
from core.exceptions import ValidationError
from core.services.stats import StatsService
from core.utils.stats_period import validate_period
from qm.views.auth import who

stats_bp = Blueprint("stats", __name__)

# Service instances
stats_service = StatsService()


def requested_period() -> str:
    """Read the ``period`` query parameter, falling back to the default when invalid.

    Returns:
        A key of ``STATS_PERIODS``.
    """
    try:
        return validate_period(request.args.get("period"))
    except ValidationError:
        return STATS_PERIOD_DEFAULT


@stats_bp.route("/stats/", methods=["GET"])
def get_stats():
    """Render the club statistics page for the requested period (``?period=``)."""
    period = requested_period()
    return render_template(
        "stats.j2",
        stats=stats_service.get_club_stats(period),
        period=period,
        period_labels=STATS_PERIOD_LABELS,
    )


@stats_bp.route("/calendrier/", methods=["GET"])
def get_calendar():
    """Render the interactive calendar page."""
    payload = who()
    return render_template("calendar.j2", payload=payload)


@stats_bp.route("/calendrier/widget/", methods=["GET"])
def get_calendar_widget():
    """Render the embeddable calendar widget."""
    return render_template("calendar_widget.j2")
