"""Member profiles and their kudos (members only).

A profile is what the dashboard shows of a member, for the others to see;
kudos are the thumbs-up, maybe with a message, table-mates leave each other:
private, the other members only see how many a member has.
"""

from dataclasses import asdict

from flask import Blueprint, g, jsonify, request

from core.models import Kudos
from core.permissions import MODERATION_MANAGE
from core.services.age_bracket import AgeBracketService
from core.services.kudos import KudosListing, KudosService
from core.services.profile import ProfileService
from core.services.profile_facts import ProfileFacts, ProfileFactsService
from core.web.markdown import render_message_markdown
from qm.api.age_brackets import age_bracket_json
from qm.api.auth import api_login_required, load_current_user, not_while_viewing_as, viewing_as
from qm.api.games import game_card
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.schemas import (
    kudos_report_schema,
    kudos_schema,
    kudos_update_schema,
    load_json_body,
    profile_facts_schema,
)

profiles_bp = Blueprint("api_profiles", __name__)

# Service instances
profile_service = ProfileService()
kudos_service = KudosService()
age_service = AgeBracketService()
facts_service = ProfileFactsService()


def _game_ref(game) -> dict | None:
    return {"id": game.id, "name": game.name, "slug": game.slug} if game else None


def message_html(message: str | None) -> str | None:
    """A kudos or letter's Markdown, rendered (sanitized; Giphy and Tenor GIFs only).

    Args:
        message: The Markdown source, or None.

    Returns:
        The HTML, or None without a message.
    """
    return str(render_message_markdown(message)) if message else None


def _campaign_ref(campaign) -> dict | None:
    if campaign is None:
        return None
    return {
        "id": campaign.id,
        "name": campaign.name,
        "emoji": campaign.emoji,
        "color": campaign.color,
    }


def kudos_json(kudos: Kudos, *, to_giver: bool = False) -> dict:
    """Serialize one kudos, or a delivered gratitude letter (the ``Kudos`` schema).

    Args:
        kudos: The kudos, its giver, receiver, game and campaign loaded.
        to_giver: Whether its giver reads it: whether the receiver reported it is
            theirs and the moderators' to know, ``reported`` stays false.

    Returns:
        Its id, giver (null for an anonymous letter, but to its giver) and receiver
        (public users), game, campaign, message, anonymity, date and report flag.
    """
    hidden = kudos.anonymous and not to_giver
    return {
        "id": kudos.id,
        "giver": None if hidden else kudos.giver.to_public_dict(),
        "receiver": kudos.receiver.to_public_dict(),
        "game": _game_ref(kudos.game),
        "campaign": _campaign_ref(kudos.campaign),
        "anonymous": kudos.anonymous,
        "message": kudos.message,
        "message_html": message_html(kudos.message),
        "created_at": kudos.created_at.isoformat(),
        "reported": kudos.reported_at is not None and not to_giver,
    }


def _listing() -> KudosListing:
    """The order (``?sort=``) and page of a kudos list."""
    page, per_page = parse_pagination_args()
    return KudosListing(sort=request.args.get("sort") or "date", page=page, per_page=per_page)


@profiles_bp.route("/users/me/profile-facts/", methods=["GET"])
@api_login_required
def get_my_profile_facts():
    """Get the caller's gender and experience.

    Returns:
        JSON ``ProfileFacts``.
    """
    return jsonify(asdict(facts_service.get(g.current_user["sub"])))


@profiles_bp.route("/users/me/profile-facts/", methods=["PUT"])
@api_login_required
@not_while_viewing_as
def update_my_profile_facts():
    """Replace the caller's gender and experience, each shown on their profile or not.

    Body: the whole ``ProfileFacts``; null removes one.

    Returns:
        JSON ``ProfileFacts`` as saved.

    Raises:
        UnauthorizedError: While viewing the site as the member (``VIEWING_AS``).
        ValidationError: An unknown gender or level (``details.field``).
    """
    facts = ProfileFacts(**load_json_body(profile_facts_schema))
    return jsonify(asdict(facts_service.update(g.current_user["sub"], facts)))


@profiles_bp.route("/users/<user_id>/profile/", methods=["GET"])
@api_login_required
def get_profile(user_id):
    """Get a member's profile: interests, current games, badges, kudos, statistics, network.

    Query parameters:
        period: ``month``, ``year`` or ``all`` (default), for the statistics.

    Args:
        user_id: Discord user ID.

    Returns:
        JSON ``MemberProfile``. ``interests.availability`` is the member's own only;
        ``age``, and each of ``facts``, is null when unknown, or not the caller's to see.

    Raises:
        NotFoundError: If the member does not exist.
        ValidationError: If the period is unknown.
    """
    viewer = load_current_user()
    profile = profile_service.get(user_id, viewer.id, request.args.get("period"))
    user = profile["user"]
    together = profile["together"]
    age = age_service.seen_by(user, viewer)
    return jsonify(
        {
            "user": {**user.to_public_dict(), "is_gm": bool(getattr(user, "is_gm", False))},
            "former": profile["former"],
            "age": age_bracket_json(age) if age and age.bracket else None,
            "facts": asdict(facts_service.seen_by(user, viewer.id)),
            "since": profile["stats"].get("since"),
            "interests": profile["interests"],
            "games": {
                role: [game_card(game) for game in games]
                for role, games in profile["games"].items()
            },
            "badges": profile["badges"],
            "kudos": {"count": profile["kudos_count"]},
            "stats": profile["stats"],
            "together": (
                {
                    "games": together["games"],
                    "sessions": together["sessions"],
                    "shared_games": [_game_ref(game) for game in together["shared_games"]],
                    "given": [kudos_json(k, to_giver=True) for k in together["given"]],
                }
                if together
                else None
            ),
            "can_moderate": viewer.has_permission(MODERATION_MANAGE),
        }
    )


@profiles_bp.route("/users/<user_id>/kudos/", methods=["GET"])
@api_login_required
def list_kudos(user_id):
    """List the kudos a member received: the member themselves, or a moderator.

    Query parameters:
        sort: ``date`` (newest first, default), ``game`` or ``member`` (the giver).
        page: Page number (default: 1).
        per_page: Items per page (default: 20, max: 100).

    Args:
        user_id: Discord user ID.

    Returns:
        Paginated list of ``Kudos``.

    Raises:
        NotFoundError: If the member does not exist.
        UnauthorizedError: If the caller is someone else (``KUDOS_PRIVATE``).
        ValidationError: If the order is unknown (``INVALID_SORT``).
    """
    caller = load_current_user()
    listing = _listing()
    result = kudos_service.received(
        user_id, caller.id, listing, caller.has_permission(MODERATION_MANAGE)
    )
    items = [kudos_json(k) for k in result.items]
    return paginated_response(items, result.total, listing.page, listing.per_page)


@profiles_bp.route("/users/me/kudos/sent/", methods=["GET"])
@api_login_required
def list_sent_kudos():
    """List the kudos the caller left, to rewrite or withdraw them.

    Query parameters:
        sort: ``date`` (newest first, default), ``game`` or ``member`` (the receiver).
        page: Page number (default: 1).
        per_page: Items per page (default: 20, max: 100).

    Returns:
        Paginated list of ``Kudos`` (``reported`` always false).

    Raises:
        ValidationError: If the order is unknown (``INVALID_SORT``).
    """
    listing = _listing()
    result = kudos_service.sent(g.current_user["sub"], listing)
    items = [kudos_json(k, to_giver=True) for k in result.items]
    return paginated_response(items, result.total, listing.page, listing.per_page)


@profiles_bp.route("/users/<user_id>/kudos/", methods=["POST"])
@api_login_required
@not_while_viewing_as
def give_kudos(user_id):
    """Leave a member a kudos for a game played together.

    Body: ``{"game_id": ..., "message"?: ...}``.

    Args:
        user_id: Discord user ID of the member thanked.

    Returns:
        Tuple of (JSON ``Kudos``, 201).

    Raises:
        ValidationError: Oneself (``SELF_KUDOS``), message too long (``MESSAGE_TOO_LONG``).
        UnauthorizedError: Not played together (``NOT_TABLEMATE``), or viewing as the
            member (``VIEWING_AS``).
        DuplicateKudosError: Already left for this game (``KUDOS_ALREADY_GIVEN``).
        RateLimitedError: Too many kudos in a short time.
    """
    data = load_json_body(kudos_schema)
    kudos = kudos_service.give(g.current_user["sub"], user_id, data["game_id"], data["message"])
    return jsonify(kudos_json(kudos, to_giver=True)), 201


@profiles_bp.route("/kudos/<int:kudos_id>/", methods=["PATCH"])
@api_login_required
@not_while_viewing_as
def update_kudos(kudos_id):
    """Rewrite the message of a kudos one left.

    Body: ``{"message": ...}`` (null or empty: a thumb alone).

    Args:
        kudos_id: The kudos.

    Returns:
        JSON ``Kudos``.

    Raises:
        UnauthorizedError: While viewing the site as the member (``VIEWING_AS``).
        NotFoundError: If it does not exist or is someone else's.
        ValidationError: If the message is too long.
    """
    data = load_json_body(kudos_update_schema)
    kudos = kudos_service.update(kudos_id, g.current_user["sub"], data["message"])
    return jsonify(kudos_json(kudos, to_giver=True))


@profiles_bp.route("/kudos/<int:kudos_id>/", methods=["DELETE"])
@api_login_required
@not_while_viewing_as
def delete_kudos(kudos_id):
    """Withdraw a kudos one left, or remove one as a moderator (``moderation.manage``).

    Args:
        kudos_id: The kudos.

    Returns:
        Empty 204 response.

    Raises:
        UnauthorizedError: While viewing the site as the member (``VIEWING_AS``).
        NotFoundError: If it does not exist or is not the caller's to delete.
    """
    caller = load_current_user()
    kudos_service.withdraw(
        kudos_id, caller.id, can_moderate=caller.has_permission(MODERATION_MANAGE)
    )
    return "", 204


@profiles_bp.route("/kudos/<int:kudos_id>/report/", methods=["POST"])
@api_login_required
@not_while_viewing_as
def report_kudos(kudos_id):
    """Report a kudos to the admins (its receiver only); its message is hidden from them.

    Body: ``{"reason"?: ...}``.

    Args:
        kudos_id: The kudos.

    Returns:
        JSON ``Kudos``.

    Raises:
        UnauthorizedError: While viewing the site as the member (``VIEWING_AS``).
        NotFoundError: If it does not exist or is not the caller's.
        ValidationError: If the reason is too long.
        RateLimitedError: Too many reports in a short time.
        DiscordAPIError: If the Discord request fails.
    """
    data = load_json_body(kudos_report_schema, optional=True)
    kudos = kudos_service.report(kudos_id, g.current_user["sub"], data.get("reason"))
    return jsonify(kudos_json(kudos))


@profiles_bp.route("/users/me/kudos/unseen/", methods=["GET"])
@api_login_required
def list_unseen_kudos():
    """The caller's kudos whose toast is still to show, newest first.

    Returns:
        JSON ``{"items": [Kudos], "total": int}`` (at most 20 items).
    """
    user_id = g.current_user["sub"]
    items = kudos_service.unseen(user_id)
    return jsonify(
        {"items": [kudos_json(k) for k in items], "total": kudos_service.count_unseen(user_id)}
    )


@profiles_bp.route("/kudos/<int:kudos_id>/seen/", methods=["POST"])
@api_login_required
def mark_kudos_seen(kudos_id):
    """Dismiss a kudos' toast (its receiver only; nothing is recorded while viewing as them).

    Args:
        kudos_id: The kudos.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If it does not exist or is not the caller's.
    """
    if not viewing_as():
        kudos_service.mark_seen(kudos_id, g.current_user["sub"])
    return "", 204


@profiles_bp.route("/users/me/kudos/seen/", methods=["POST"])
@api_login_required
def mark_all_kudos_seen():
    """Dismiss every waiting toast of the caller's kudos.

    Returns:
        JSON ``{"dismissed": int}``.
    """
    if viewing_as():
        return jsonify({"dismissed": 0})
    return jsonify({"dismissed": kudos_service.mark_all_seen(g.current_user["sub"])})
