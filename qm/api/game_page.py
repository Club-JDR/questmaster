"""The game page's endpoints: its public read model, the report and the GM's notification.

``GET /games/<slug>/page/`` is what the game details page shows, readable by
anyone: users as public users, the Markdown rendered
server-side, each person's experience with the game's system (and the RPG
experience players show on their profile, for members only), and the Discord
channel link for the people who may open it. Drafts stay their GM's and the
admins'. ``GameDetail`` (``GET /games/<slug>/``) stays the full, members-only
representation the write endpoints answer with.
"""

from flask import Blueprint, g, jsonify

from core.models import Game, User
from core.services.game import AlertDetails, GameService
from core.services.profile_facts import ProfileFactsService
from core.services.setting import SettingsService
from core.services.system import SystemService
from core.web.markdown import render_markdown
from qm.api.access import (
    can_manage_game,
    ensure_game_editor,
    ensure_game_participant,
    ensure_game_visible,
    is_game_participant,
)
from qm.api.auth import (
    api_login_optional,
    api_login_required,
    load_current_user,
    not_while_viewing_as,
)
from qm.api.games import game_detail, without_discord_ids
from qm.api.schemas import alert_schema, carry_over_schema, game_message_schema, load_json_body

game_page_bp = Blueprint("api_game_page", __name__)

game_service = GameService()
system_service = SystemService()
facts_service = ProfileFactsService()
settings_service = SettingsService()


def _markdown_html(text: str | None) -> str | None:
    return str(render_markdown(text)) if text else None


def _channel_url(game: Game) -> str | None:
    guild_id = settings_service.get("DISCORD_GUILD_ID")
    if not (game.channel and guild_id):
        return None
    return f"https://discord.com/channels/{guild_id}/{game.channel}"


def _system_stats(game: Game) -> dict:
    """Experience of the GM and of each player with the game's system, this game left out."""
    players = system_service.get_players_stats(
        game.system_id, [p.id for p in game.players], exclude_game_id=game.id
    )
    return {
        "gm": system_service.get_gm_stats(game.system_id, game.gm_id, exclude_game_id=game.id),
        "players": players,
    }


def _discord_retry(game: Game, user: User | None) -> dict | None:
    """The retries left after a failed Discord setup (GM and admins only)."""
    retry = game_service.discord_retry(game) if can_manage_game(game, user) else None
    if retry is None:
        return None
    return {"remaining": retry.remaining, "available_at": retry.available_at.isoformat()}


def game_page(game: Game, user: User | None) -> dict:
    """Serialize a game for its details page (the ``GamePage`` schema).

    Args:
        game: The game.
        user: The caller with live roles, or None (anonymous).

    Returns:
        The game's fields, its relationships with public users, the rendered
        Markdown, ``discord_sync``, ``discord_retry`` (GM and admins only, else
        null), ``channel_url`` (GM, admins and players only, else null),
        ``system_stats`` and ``declared_experience`` (the level players show
        on their profile, by id; empty for an anonymous caller, as profiles are).
    """
    viewers = game_service.list_viewers(game.id)
    game_fields = game.to_dict()
    return {
        **(game_fields if can_manage_game(game, user) else without_discord_ids(game_fields)),
        "gm": game.gm.to_public_dict(),
        "system": game.system.to_dict(),
        "vtt": game.vtt.to_dict() if game.vtt else None,
        "special_event": game.special_event.to_dict() if game.special_event else None,
        "players": [player.to_public_dict() for player in game.players],
        "viewers": [viewer.user.to_public_dict() for viewer in viewers],
        "sessions": [s.to_dict() for s in sorted(game.sessions, key=lambda s: s.start)],
        "description_html": _markdown_html(game.description),
        "complement_html": _markdown_html(game.complement),
        "discord_sync": game_service.discord_sync(game),
        "discord_retry": _discord_retry(game, user),
        "channel_url": _channel_url(game) if is_game_participant(game, user) else None,
        "system_stats": _system_stats(game),
        "declared_experience": facts_service.shown_experiences(game.players) if user else {},
    }


@game_page_bp.route("/games/<slug>/page/", methods=["GET"])
@api_login_optional
def get_game_page(slug):
    """What the game details page shows; public, but a draft is its GM's and the admins'.

    Args:
        slug: Game slug.

    Returns:
        The ``GamePage`` object.

    Raises:
        NotFoundError: No such game, or a draft the caller may not manage.
    """
    user = load_current_user() if g.current_user else None
    game = game_service.get_by_slug(slug)
    ensure_game_visible(game, user)
    return jsonify(game_page(game, user))


@game_page_bp.route("/games/<slug>/alert/", methods=["POST"])
@api_login_required
@not_while_viewing_as
def send_alert(slug):
    """Report a problem on a game to the admins (GM, admins and players).

    Body: ``{"message": "...", "reason": ..., "target_id": ..., "session_id": ...}``,
    all but the message optional: the template it started from, the person and the
    session concerned. The GM only sees that a report was made.

    Args:
        slug: Game slug.

    Returns:
        Empty body, HTTP 204.

    Raises:
        UnauthorizedError: If the caller does not take part in the game, or
            ``VIEWING_AS`` in an admin's view-as session.
        ValidationError: Empty message, unknown reason, or a person or session
            not the game's (``field: target_id`` / ``session_id``).
    """
    user = load_current_user()
    ensure_game_participant(game_service.get_by_slug(slug), user)
    body = load_json_body(alert_schema)
    details = AlertDetails(body.get("reason"), body.get("target_id"), body.get("session_id"))
    game_service.send_alert(slug, body["message"], user.id, details)
    return "", 204


@game_page_bp.route("/games/<slug>/notify/", methods=["POST"])
@api_login_required
@not_while_viewing_as
def notify_players(slug):
    """Post the GM's message in the game channel, mentioning its players.

    Body: ``{"message": "..."}``.

    Args:
        slug: Game slug.

    Returns:
        Empty body, HTTP 204.

    Raises:
        UnauthorizedError: If the caller is neither the GM nor an admin, or
            ``VIEWING_AS`` in an admin's view-as session.
        ValidationError: Empty message, no channel (``field: channel``) or
            ``MESSAGE_TOO_LONG`` once the mentions are added (``details.overflow``).
        DiscordAPIError: The message could not be posted (502).
    """
    user = load_current_user()
    ensure_game_editor(game_service.get_by_slug(slug), user)
    body = load_json_body(game_message_schema)
    game_service.notify_players(slug, body["message"], user_id=user.id)
    return "", 204


@game_page_bp.route("/games/<slug>/players/carry-over/", methods=["POST"])
@api_login_required
def carry_over_players(slug):
    """Register some of a campaign's players on the one-shot branched off it.

    Body: ``{"source_slug": "...", "player_ids": ["..."]}``; ids that are not the
    source game's players are ignored.

    Args:
        slug: Slug of the new one-shot.

    Returns:
        The one-shot (``GameDetail``), HTTP 200.

    Raises:
        UnauthorizedError: If the caller is neither the GM nor an admin of both
            games (another GM's players are not theirs to register).
        NotFoundError: Either game does not exist.
    """
    user = load_current_user()
    ensure_game_editor(game_service.get_by_slug(slug), user)
    body = load_json_body(carry_over_schema)
    ensure_game_editor(game_service.get_by_slug(body["source_slug"]), user)
    game = game_service.carry_over_players(slug, body["source_slug"], body["player_ids"])
    return jsonify(game_detail(game, game_service))
