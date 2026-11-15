"""The embeddable calendar widget.

The ``/stats/`` and ``/calendrier/`` pages moved to the Vue front
(``qm.views.front``); the widget (``/calendrier/widget/``), embedded on other
sites, stays a standalone page on ``assets/js/calendar.js``.
"""

from flask import Blueprint, render_template

stats_bp = Blueprint("stats", __name__)


@stats_bp.route("/calendrier/widget/", methods=["GET"])
def get_calendar_widget():
    """Render the embeddable calendar widget."""
    return render_template("calendar_widget.j2")
