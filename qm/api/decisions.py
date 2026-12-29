"""The admins' decisions: asked here or with ``/decision``, voted on Discord, edited here."""

from flask import Blueprint, g, jsonify

from core.models import Decision, DecisionEdit
from core.services.decision import DecisionChange, DecisionDraft, DecisionService
from core.services.setting import SettingsService
from qm.api.auth import api_admin_required, not_while_viewing_as
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.schemas import decision_change_schema, decision_schema, load_json_body

decisions_bp = Blueprint("api_decisions", __name__)

decision_service = DecisionService()


def _message_url(decision: Decision) -> str | None:
    if not decision.message_id:
        return None
    guild_id = SettingsService().get("DISCORD_GUILD_ID")
    return f"https://discord.com/channels/{guild_id}/{decision.channel_id}/{decision.message_id}"


def _public(user) -> dict | None:
    return user.to_public_dict() if user else None


def _edit_json(edit: DecisionEdit) -> dict:
    return {
        "id": edit.id,
        "user": _public(edit.user),
        "created_at": edit.created_at.isoformat(),
        "reason": edit.reason,
        "reset_votes": edit.reset_votes,
        "changes": edit.changes,
        "votes": [
            {"user": _public(vote.user), "before": vote.before, "after": vote.after}
            for vote in edit.votes
        ],
    }


def decision_json(decision: Decision) -> dict:
    """Serialize a decision (the ``Decision`` schema).

    Args:
        decision: The decision.

    Returns:
        What was asked, by whom, the votes by name, the outcome and the edits.
    """
    return {
        "id": decision.id,
        "subject": decision.subject,
        "detail": decision.detail,
        "link": decision.link,
        "message_url": _message_url(decision),
        "created_by": _public(decision.created_by),
        "created_at": decision.created_at.isoformat(),
        "ends_at": decision.ends_at.isoformat(),
        "closed_at": decision.closed_at.isoformat() if decision.closed_at else None,
        "majority": decision.majority,
        "min_votes": decision.min_votes,
        "closes_early": decision.closes_early,
        "outcome": decision.outcome,
        "votes": [
            {
                "id": vote.id,
                "user": _public(vote.user),
                "choice": vote.choice,
            }
            for vote in decision.votes
        ],
        "edits": [_edit_json(edit) for edit in decision.edits],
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


@decisions_bp.route("/decisions/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def create_decision():
    """Ask the admins for a decision; the bot posts it in the decisions' channel.

    Returns:
        The decision, 201.

    Raises:
        ValidationError: A wrong ``field``, or code ``DECISIONS_NO_CHANNEL`` (400).
    """
    draft = DecisionDraft(**load_json_body(decision_schema))
    return jsonify(decision_json(decision_service.create(draft, g.api_user.id))), 201


@decisions_bp.route("/decisions/<int:decision_id>/", methods=["PUT"])
@api_admin_required
@not_while_viewing_as
def edit_decision(decision_id):
    """Edit a decision (any admin): an open one's text and end, a closed one's votes, saying why.

    Args:
        decision_id: The decision.

    Returns:
        The decision as edited.

    Raises:
        NotFoundError: If the decision does not exist (404).
        ValidationError: A wrong ``field``, or code ``DECISION_OPEN`` (votes or a reason for an
            open one), ``DECISION_CLOSED`` (anything but the votes for a closed one),
            ``DECISION_CANCELLED`` or ``DECISION_UNCHANGED`` (400).
    """
    change = DecisionChange(**load_json_body(decision_change_schema))
    return jsonify(decision_json(decision_service.edit(decision_id, change, g.api_user.id)))
