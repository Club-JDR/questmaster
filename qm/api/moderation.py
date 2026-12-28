"""Moderation endpoints: the infractions log (``moderation.manage``).

Thin controllers over ``ModerationService``, which owns the rules (reason
required, known severity, existing user). The issuing moderator is the
caller, never a body field.
"""

from flask import Blueprint, g, jsonify, request

from config.constants import DEFAULT_AVATAR, FORMER_MEMBER_NAME, INFRACTION_SEVERITY_LABELS
from core.models import Infraction
from core.permissions import MODERATION_MANAGE
from core.services.moderation import ModerationPost, ModerationService
from core.services.user import UserService
from core.utils.rules_message import article_label, sanction_name
from core.utils.timezone import to_utc
from qm.api.auth import api_permission_required
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.schemas import infraction_schema, load_json_body

moderation_bp = Blueprint("api_moderation", __name__)

moderation_service = ModerationService()
user_service = UserService()


def _warned_user(infraction: Infraction) -> dict:
    """The warned member as a public user; their id is all that is left of a deleted one."""
    if infraction.user:
        return infraction.user.to_public_dict()
    return {
        "id": infraction.user_id,
        "name": f"{FORMER_MEMBER_NAME} ({infraction.user_id})",
        "avatar": DEFAULT_AVATAR,
    }


def _cited_article(infraction: Infraction) -> dict | None:
    """The article breached, as it read then, and how (the ``CitedRuleArticle`` schema)."""
    cited = moderation_service.cited_article(infraction)
    if cited is None:
        return None
    breach = moderation_service.cited_breach(infraction)
    return {
        "id": cited.article["id"],
        "document": cited.document,
        "label": article_label(cited.document, cited.number),
        "emoji": cited.article["emoji"],
        "title": cited.article["title"],
        "version": infraction.rule_version.number,
        "breach": {"id": breach["id"], "label": breach["label"]} if breach else None,
    }


def _infraction_dict(infraction: Infraction) -> dict:
    """Serialise an infraction (the ``Infraction`` schema).

    Args:
        infraction: Infraction instance.

    Returns:
        The infraction, with the warned user and the moderator as public users.
    """
    return {
        "id": infraction.id,
        "user": _warned_user(infraction),
        "admin": infraction.admin.to_public_dict() if infraction.admin else None,
        "severity": infraction.severity,
        "rule_article": infraction.rule_article,
        "cited_article": _cited_article(infraction),
        "message_link": infraction.message_link,
        "moderation_post_id": infraction.moderation_post_id,
        "todo": {"id": infraction.todo.id, "title": infraction.todo.title}
        if infraction.todo
        else None,
        "reason": infraction.reason,
        "created_at": infraction.created_at.isoformat(),
    }


def _service_data(body: dict) -> dict:
    """Turn a validated body into ``ModerationService`` data (issue date in UTC)."""
    if body.get("created_at") is not None:
        body["created_at"] = to_utc(body["created_at"])
    return body


@moderation_bp.route("/infractions/", methods=["GET"])
@api_permission_required(MODERATION_MANAGE)
def list_infractions():
    """List infractions, newest first, paginated.

    Query parameters:
        page, per_page: Pagination.
        search: Matched against the rule, the reason and the user.
        severity: Keep one severity level (0 note, 1 reminder, 2 warning).

    Returns:
        Paginated JSON envelope of infractions.
    """
    page, per_page = parse_pagination_args()
    severity = request.args.get("severity", type=int)
    if severity not in INFRACTION_SEVERITY_LABELS:
        severity = None
    pagination = moderation_service.list_paginated(
        page=page,
        per_page=per_page,
        search=(request.args.get("search") or "").strip() or None,
        severity=severity,
    )
    return paginated_response(
        [_infraction_dict(i) for i in pagination.items], pagination.total, page, per_page
    )


@moderation_bp.route("/users/<user_id>/infractions/", methods=["GET"])
@api_permission_required(MODERATION_MANAGE)
def list_user_infractions(user_id):
    """List every infraction issued against a user, newest first (a deleted one included).

    Args:
        user_id: Discord user ID.

    Returns:
        JSON array of infractions.

    Raises:
        NotFoundError: If the user does not exist and has no infraction.
    """
    infractions = moderation_service.list_for_user(user_id)
    if not infractions:
        user_service.get_by_id(user_id)
    return jsonify([_infraction_dict(i) for i in infractions])


@moderation_bp.route("/users/<user_id>/infractions/", methods=["POST"])
@api_permission_required(MODERATION_MANAGE)
def create_infraction(user_id):
    """Record an infraction against a user, issued by the caller.

    Args:
        user_id: Discord user ID of the warned user.

    Returns:
        Tuple of (JSON infraction, 201).

    Raises:
        NotFoundError: If the user does not exist.
        ValidationError: If the body is invalid.
    """
    data = _service_data(load_json_body(infraction_schema))
    infraction = moderation_service.create(user_id, {**data, "admin_id": g.api_user.id})
    return jsonify(_infraction_dict(infraction)), 201


def _post_dict(post: ModerationPost) -> dict:
    """Serialise a post of the moderation forum (the ``ModerationPost`` schema)."""
    return {
        "id": post.id,
        "name": post.name,
        "archived": post.archived,
        "todo": {"id": post.todo.id, "title": post.todo.title} if post.todo else None,
        "about_member": post.about_member,
    }


@moderation_bp.route("/users/<user_id>/moderation-posts/", methods=["GET"])
@api_permission_required(MODERATION_MANAGE)
def list_moderation_posts(user_id):
    """List the posts of the moderation forum an infraction against a member may be linked to.

    Read from the tasks and the scheduler's copy of the forum, never from Discord.

    Args:
        user_id: Discord user ID of the member.

    Returns:
        JSON array of posts: the member's tasks' posts, then those naming them, then the others.
    """
    return jsonify([_post_dict(post) for post in moderation_service.moderation_posts(user_id)])


@moderation_bp.route("/users/<user_id>/sanction-plan/", methods=["GET"])
@api_permission_required(MODERATION_MANAGE)
def get_sanction_plan(user_id):
    """What the sanctions table plans if a member breaches an article that way once more.

    Query parameters:
        article_id: An article in force.
        breach_id: A breach of its sanctions table.

    Args:
        user_id: Discord user ID of the member.

    Returns:
        JSON ``SanctionPlan``.

    Raises:
        ValidationError: If the rules in force have no such breach (``rule_breach_id``).
    """
    plan = moderation_service.planned_sanction(
        user_id,
        request.args.get("article_id", type=int),
        request.args.get("breach_id", ""),
    )
    return jsonify(
        {
            "occurrence": plan.occurrence,
            "sanction": {"level": plan.step["level"], "name": sanction_name(plan.step)},
            "warnings": plan.warnings,
        }
    )


@moderation_bp.route("/infractions/<int:infraction_id>/", methods=["GET"])
@api_permission_required(MODERATION_MANAGE)
def get_infraction(infraction_id):
    """Get one infraction.

    Args:
        infraction_id: Infraction ID.

    Returns:
        JSON infraction.

    Raises:
        NotFoundError: If the infraction does not exist.
    """
    return jsonify(_infraction_dict(moderation_service.get_by_id(infraction_id)))


@moderation_bp.route("/infractions/<int:infraction_id>/", methods=["PATCH"])
@api_permission_required(MODERATION_MANAGE)
def update_infraction(infraction_id):
    """Update some fields of an infraction (the warned user and moderator stay).

    Args:
        infraction_id: Infraction ID.

    Returns:
        JSON updated infraction.

    Raises:
        NotFoundError: If the infraction does not exist.
        ValidationError: If the body is invalid.
    """
    data = _service_data(load_json_body(infraction_schema, partial=True))
    return jsonify(_infraction_dict(moderation_service.update(infraction_id, data)))


@moderation_bp.route("/infractions/<int:infraction_id>/", methods=["DELETE"])
@api_permission_required(MODERATION_MANAGE)
def delete_infraction(infraction_id):
    """Delete an infraction.

    Args:
        infraction_id: Infraction ID.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If the infraction does not exist.
    """
    moderation_service.delete(infraction_id)
    return "", 204
