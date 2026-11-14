"""Statistics helpers and the embeddable calendar widget.

The ``/stats/`` and ``/calendrier/`` pages moved to the Vue front
(``qm.views.front``); the widget (``/calendrier/widget/``), embedded on other
sites, stays a standalone page on ``assets/js/calendar.js``.
"""

from flask import Blueprint, render_template, request

from config.constants import STATS_PERIOD_DEFAULT
from core.exceptions import ValidationError
from core.utils.stats_period import validate_period

stats_bp = Blueprint("stats", __name__)


def requested_period() -> str:
    """Read the ``period`` query parameter, falling back to the default when invalid.

    Returns:
        A key of ``STATS_PERIODS``.
    """
    try:
        return validate_period(request.args.get("period"))
    except ValidationError:
        return STATS_PERIOD_DEFAULT


@stats_bp.route("/calendrier/widget/", methods=["GET"])
def get_calendar_widget():
    """Render the embeddable calendar widget."""
    return render_template("calendar_widget.j2")
