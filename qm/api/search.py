"""Search endpoints: the header's quick search and the games list's saved searches."""

from flask import Blueprint, g, jsonify, request

from core.services.quick_search import QuickSearchResult, QuickSearchService
from core.services.saved_search import SavedSearchService
from qm.api.auth import api_login_optional, api_login_required, load_current_user
from qm.api.schemas import (
    load_json_body,
    saved_search_order_schema,
    saved_search_schema,
    saved_search_update_schema,
)

search_bp = Blueprint("api_search", __name__)

quick_search_service = QuickSearchService()
saved_search_service = SavedSearchService()


def _quick_search_json(result: QuickSearchResult) -> dict:
    """Serialize a quick search (the ``QuickSearch`` schema): names and what links to them."""
    return {
        "games": [
            {
                "slug": game.slug,
                "name": game.name,
                "type": game.type,
                "status": game.status,
                "system": game.system.name if game.system else None,
                "gm": game.gm.name if game.gm else None,
            }
            for game in result.games
        ],
        "gms": [{"id": user.id, "name": user.name} for user in result.gms],
        "members": [user.to_public_dict() for user in result.members],
        "systems": [{"id": system.id, "name": system.name} for system in result.systems],
        "events": [
            {
                "id": event.id,
                "name": event.name,
                "emoji": event.emoji,
                "color": event.color,
                "active": event.active,
            }
            for event in result.events
        ],
        "trophies": [
            {"id": trophy.id, "name": trophy.name, "icon": trophy.icon}
            for trophy in result.trophies
        ],
        "help": [
            {"slug": article.slug, "title": article.title, "category": article.category}
            for article in result.help
        ],
    }


@search_bp.route("/search/", methods=["GET"])
@api_login_optional
def quick_search():
    """Match a term against games, GMs, members, systems, events and badges (the header's search).

    Public; a token adds the caller's drafts and the members (their profile is members only).

    Query parameters:
        q: The term (2 characters at least, else every list is empty).

    Returns:
        JSON ``QuickSearch``.
    """
    viewer = load_current_user() if g.current_user else None
    result = quick_search_service.search(request.args.get("q", ""), viewer)
    return jsonify(_quick_search_json(result))


@search_bp.route("/users/me/saved-searches/", methods=["GET"])
@api_login_required
def list_saved_searches():
    """The caller's saved searches of the games list, oldest first.

    Returns:
        JSON array of ``SavedSearch``.
    """
    return jsonify(saved_search_service.list_for_user(g.current_user["sub"]))


@search_bp.route("/users/me/saved-searches/", methods=["POST"])
@api_login_required
def create_saved_search():
    """Save a search of the games list under a name.

    Body: ``{"name": ..., "query": ...}`` (``query``: the list's URL query string).

    Returns:
        Tuple of (JSON ``SavedSearch``, 201).

    Raises:
        ValidationError: If the name or query is empty or too long, or the
            caller has too many (``SAVED_SEARCHES_FULL``).
    """
    data = load_json_body(saved_search_schema)
    saved = saved_search_service.create(g.current_user["sub"], data["name"], data["query"])
    return jsonify(saved), 201


@search_bp.route("/users/me/saved-searches/order/", methods=["PUT"])
@api_login_required
def reorder_saved_searches():
    """Put the caller's saved searches in a new order.

    Body: ``{"ids": [...]}``, every one of their searches' ids, once each.

    Returns:
        JSON array of ``SavedSearch``, in the new order.

    Raises:
        ValidationError: If the ids are not exactly the caller's.
    """
    data = load_json_body(saved_search_order_schema)
    return jsonify(saved_search_service.reorder(g.current_user["sub"], data["ids"]))


@search_bp.route("/users/me/saved-searches/<search_id>/", methods=["PATCH"])
@api_login_required
def update_saved_search(search_id):
    """Rename one of the caller's saved searches, or change its filters.

    Body: ``{"name"?, "query"?}``, a key left out kept.

    Args:
        search_id: The saved search's id.

    Returns:
        JSON ``SavedSearch``, updated.

    Raises:
        ValidationError: If the name or query is empty or too long.
        NotFoundError: If the caller has no such search.
    """
    data = load_json_body(saved_search_update_schema)
    saved = saved_search_service.update(
        g.current_user["sub"], search_id, data.get("name"), data.get("query")
    )
    return jsonify(saved)


@search_bp.route("/users/me/saved-searches/<search_id>/", methods=["DELETE"])
@api_login_required
def delete_saved_search(search_id):
    """Delete one of the caller's saved searches.

    Args:
        search_id: The saved search's id.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If the caller has no such search.
    """
    saved_search_service.delete(g.current_user["sub"], search_id)
    return "", 204
