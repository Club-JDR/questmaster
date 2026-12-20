"""The admins' decisions, read-only: they are asked and voted on Discord (``/decision``)."""

from flask import Blueprint

from core.models import Decision
from core.services.decision import DecisionService
from core.services.setting import SettingsService
from qm.api.auth import api_admin_required
from qm.api.pagination import paginated_response, parse_pagination_args

decisions_bp = Blueprint("api_decisions", __name__)

decision_service = DecisionService()


def _message_url(decision: Decision) -> str | None:
    if not decision.message_id:
        return None
    guild_id = SettingsService().get("DISCORD_GUILD_ID")
    return f"https://discord.com/channels/{guild_id}/{decision.channel_id}/{decision.message_id}"


def decision_json(decision: Decision) -> dict:
    """Serialize a decision (the ``Decision`` schema).

    Args:
        decision: The decision.

    Returns:
        What was asked, by whom, the votes by name and the outcome.
    """
    author = decision.created_by
    return {
        "id": decision.id,
        "subject": decision.subject,
        "detail": decision.detail,
        "link": decision.link,
        "message_url": _message_url(decision),
        "created_by": author.to_public_dict() if author else None,
        "created_at": decision.created_at.isoformat(),
        "ends_at": decision.ends_at.isoformat(),
        "closed_at": decision.closed_at.isoformat() if decision.closed_at else None,
        "majority": decision.majority,
        "closes_early": decision.closes_early,
        "outcome": decision.outcome,
        "votes": [
            {
                "id": vote.id,
                "user": vote.user.to_public_dict() if vote.user else None,
                "choice": vote.choice,
            }
            for vote in decision.votes
        ],
    }


@decisions_bp.route("/decisions/", methods=["GET"])
@api_admin_required
def list_decisions():
    """List the decisions, the latest first.

    Query parameters: ``page``, ``per_page``.

    Returns:
        JSON pagination envelope of decisions.
    """
    page, per_page = parse_pagination_args()
    result = decision_service.list_paginated(page, per_page)
    return paginated_response(
        [decision_json(decision) for decision in result.items], result.total, page, per_page
    )
