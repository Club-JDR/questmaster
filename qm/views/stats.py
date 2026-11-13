"""Statistics and calendar views."""

from collections import Counter

from dateutil.relativedelta import relativedelta
from flask import Blueprint, render_template, request

from core.services.game_session import GameSessionService
from core.services.stats import StatsService
from core.utils.dates import strftime_fr
from qm.views.auth import who

stats_bp = Blueprint("stats", __name__)

# Service instances
session_service = GameSessionService()
stats_service = StatsService()


@stats_bp.route("/stats/", methods=["GET"])
def get_stats():
    """Render the statistics page (app-wide overview + monthly breakdown)."""
    year = request.args.get("year", type=int)
    month = request.args.get("month", type=int)
    # An explicit period in the query string means the user navigated to (or
    # paged through) the monthly breakdown; keep that tab active on render.
    monthly_view = year is not None or month is not None

    stats = session_service.get_stats_for_period(year, month)
    overview = stats_service.get_global_stats()

    base_day = stats["base_day"]
    last_day = stats["last_day"]
    prev_month_date = base_day - relativedelta(months=1)
    next_month_date = base_day + relativedelta(months=1)

    return render_template(
        "stats.j2",
        overview=overview,
        monthly_view=monthly_view,
        base_day=strftime_fr(base_day, "%B %Y"),
        last_day=strftime_fr(last_day, "%a %d/%m"),
        num_os=stats["num_os"],
        num_campaign=stats["num_campaign"],
        os=stats["os_games"],
        campaign=stats["campaign_games"],
        mjs=sorted(Counter(stats["gm_names"]).items(), key=lambda x: x[1], reverse=True),
        year=base_day.year,
        month=base_day.month,
        prev_year=prev_month_date.year,
        prev_month=prev_month_date.month,
        next_year=next_month_date.year,
        next_month=next_month_date.month,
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
