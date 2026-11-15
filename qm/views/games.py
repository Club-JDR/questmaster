"""Game announcement views."""

import logging
from urllib.parse import urlencode

from flask import Blueprint, flash, redirect, render_template, request, url_for

from config.constants import (
    GAME_DETAILS_PATH,
    GAMES_LIST_PATH,
    STATS_PERIOD_LABELS,
)
from core.exceptions import (
    DiscordAPIError,
    GamePostingBlockedError,
    PastDateError,
    QuestMasterError,
    UnauthorizedError,
)
from core.services.game import GameService
from core.services.setting import SettingsService
from core.services.stats import StatsService
from core.services.system import SystemService
from core.services.user import UserService
from core.services.vtt import VttService
from core.utils.game_filters import get_filtered_games
from core.utils.game_form_defaults import resolve_game_form_defaults
from qm.views.auth import abort_if_not_gm, login_required, who
from qm.views.stats import requested_period

logger = logging.getLogger(__name__)

game_bp = Blueprint("annonces", __name__)

# Configurables
GAME_FORM_TEMPLATE = "game_form.j2"
GAME_EDIT_FORM_ROUTE = "annonces.get_game_edit_form"

# Flashed when publishing a draft whose start date is in the past.
_PAST_DATE_MESSAGE = (
    "La date de la partie est dans le passé : la première session serait créée "
    "dans le passé. Modifiez la date ou confirmez la publication."
)

# Flashed when a GM blocked by an admin tries to create or publish a game.
_POSTING_BLOCKED_MESSAGE = (
    "Vous n'êtes pas autorisé·e à poster des annonces. Contactez un·e administrateur·rice."
)
# Publish only commits the transition: the Discord side follows within seconds.
_PUBLISHED_PENDING_SUFFIX = " Le salon Discord et l'annonce sont en cours de création."

# Service instances
game_service = GameService()
system_service = SystemService()
vtt_service = VttService()
stats_service = StatsService()
settings_service = SettingsService()
user_service = UserService()


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------


def _serialize_games(games):
    """Serialize a list of Game ORM objects to dicts with relationships."""
    game_service.load_history(games)
    return [g.to_dict(include_relationships=True) for g in games]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@game_bp.route("/", methods=["GET"])
def dashboard():
    """Personalised landing dashboard.

    Renders fast: only the open-games preview is computed here. For members, the
    agenda + stats panels (heavier, cached queries) are lazy-loaded client-side
    from :func:`dashboard_panels`. Anonymous visitors see the open games only.
    """
    preview = game_service.get_open_preview(who())
    return render_template(
        "dashboard.j2",
        open_games=_serialize_games(preview["open_games"]),
        open_hidden=preview["open_hidden"],
        agenda=None,
        stats=None,
    )


@game_bp.route("/tableau-de-bord/panneaux/", methods=["GET"])
@login_required
def dashboard_panels():
    """Lazy-loaded fragment: the member's agenda + statistics panels.

    Computes the per-user dashboard data for the requested ``?period=``
    (memoised by ``StatsService`` for a few minutes) and renders just the panels
    markup for client-side injection; the period buttons re-fetch it.
    """
    payload = who()
    period = requested_period()
    data = stats_service.get_dashboard_stats(
        payload["user_id"], settings_service.get_dashboard_agenda_limit(), period
    )
    return render_template(
        "dashboard_panels.j2",
        agenda=data["agenda"],
        stats=data["stats"],
        period=period,
        period_labels=STATS_PERIOD_LABELS,
    )


@game_bp.route("/annonces/cards/", methods=["GET"])
def game_cards():
    """Return the open games' cards as an HTML fragment (the dashboard's live refresh).

    Only the Jinja dashboard (``cards.js``) still uses it: the game lists are the
    Vue front's (``GET /api/v1/games/``).
    """
    games, _ = get_filtered_games(request.args, who())
    return render_template("game_cards_container.j2", games=_serialize_games(games.items))


def _resolve_gm_id(payload, data):
    """Resolve the GM a new game should be attributed to.

    The creation form carries a ``gm_id`` field, but it is only ever a
    hidden input pre-filled with the requester's own id — never a real
    picker — so it can't be trusted: a tampered submission could otherwise
    attribute the game to an arbitrary user and dodge that user's own
    ``can_post_games`` block. Regular GMs are therefore always attributed as
    themselves. Admins are trusted to post on behalf of another user, so
    their submitted ``gm_id`` is honored when present.

    Args:
        payload: Auth payload (from ``who()``).
        data: Submitted form data.

    Returns:
        The GM id to attribute the new game to.
    """
    if payload["is_admin"] and data.get("gm_id"):
        return data["gm_id"]
    return payload["user_id"]


@game_bp.route("/annonce/", methods=["GET"])
@login_required
def get_game_form():
    """Get form to create a new game."""
    payload = who()
    abort_if_not_gm(payload)
    if not payload.get("can_post_games", True):
        flash(_POSTING_BLOCKED_MESSAGE, "danger")
        return redirect(GAMES_LIST_PATH)
    systems = system_service.get_all()
    vtts = vtt_service.get_all()
    user = user_service.get_by_id(payload["user_id"])
    return render_template(
        GAME_FORM_TEMPLATE,
        systems=systems,
        vtts=vtts,
        defaults=resolve_game_form_defaults(user=user, systems=systems, vtts=vtts),
    )


@game_bp.route("/annonce/", methods=["POST"])
@login_required
def create_game():
    """Create a new game announcement."""
    payload = who()
    if not payload["is_gm"] and not payload["is_admin"]:
        logger.warning(
            f"Unauthorized game creation attempt by user: {payload.get('user_id', 'Unknown')}"
        )
        flash("Vous devez être MJ pour poster une annonce.", "danger")
        return redirect(GAMES_LIST_PATH)

    data = request.values.to_dict()
    gm_id = _resolve_gm_id(payload, data)
    action = data.get("action")
    allow_past_date = data.get("confirm_past_date") == "1"

    try:
        game = game_service.create(data, gm_id)
        if action in ("open", "open-silent"):
            try:
                game_service.publish(
                    game.slug,
                    silent=(action == "open-silent"),
                    user_id=payload["user_id"],
                    allow_past_date=allow_past_date,
                )
            except PastDateError:
                # The draft is saved; send the GM back to fix the date or confirm.
                flash(_PAST_DATE_MESSAGE, "warning")
                return redirect(url_for(GAME_EDIT_FORM_ROUTE, slug=game.slug))
            msg = f"Annonce {game.name} postée.{_PUBLISHED_PENDING_SUFFIX}"
        else:
            msg = f"Annonce {game.name} enregistrée."
    except GamePostingBlockedError:
        flash(_POSTING_BLOCKED_MESSAGE, "danger")
        return redirect(GAMES_LIST_PATH)
    except QuestMasterError:
        logger.exception("Failed to save game")
        flash("Une erreur est survenue pendant la création de l'annonce.", "danger")
        return redirect(GAMES_LIST_PATH)

    flash(msg, "success")
    return redirect(GAME_DETAILS_PATH.format(slug=game.slug))


@game_bp.route("/annonces/<slug>/editer/", methods=["POST"])
@login_required
def edit_game(slug):
    """Edit an existing game announcement."""
    payload = who()
    game = _get_game_if_authorized(payload, slug)
    was_draft = game.status == "draft"
    data = request.values.to_dict()
    action = data.get("action")
    allow_past_date = data.get("confirm_past_date") == "1"

    try:
        game = game_service.update(slug, data, user_id=payload["user_id"])
        msg = "Annonce modifiée."

        if was_draft and action in ("open", "open-silent"):
            game_service.publish(
                game.slug,
                silent=(action == "open-silent"),
                user_id=payload["user_id"],
                allow_past_date=allow_past_date,
            )
            msg = (
                "Annonce modifiée et ouverte."
                if action == "open-silent"
                else "Annonce modifiée et postée."
            ) + _PUBLISHED_PENDING_SUFFIX
    except PastDateError:
        # Edits are saved (still a draft); send the GM back to fix the date or confirm.
        flash(_PAST_DATE_MESSAGE, "warning")
        return redirect(url_for(GAME_EDIT_FORM_ROUTE, slug=game.slug))
    except GamePostingBlockedError:
        # Edits are saved (still a draft); only the publish step was blocked.
        flash(_POSTING_BLOCKED_MESSAGE, "danger")
        return redirect(GAME_DETAILS_PATH.format(slug=slug))
    except DiscordAPIError:
        logger.exception(f"Discord error while editing game {slug}")
        flash("Une erreur est survenue pendant l'enregistrement.", "danger")
        return redirect(GAME_DETAILS_PATH.format(slug=slug))
    except QuestMasterError:
        logger.exception(f"Failed to edit game {slug}")
        flash("Une erreur est survenue pendant l'enregistrement.", "danger")
        return redirect(GAME_DETAILS_PATH.format(slug=slug))

    flash(msg, "success")
    return redirect(GAME_DETAILS_PATH.format(slug=game.slug))


@game_bp.route("/annonces/<slug>/cloner/", methods=["GET"])
@game_bp.route("/annonces/<slug>/editer/", methods=["GET"])
@login_required
def get_game_edit_form(slug):
    """Get form to edit or clone a game."""
    payload = who()
    game = _get_game_if_authorized(payload, slug)
    if request.path.endswith("/cloner/"):
        flash("Vous êtes en train de cloner une annonce.", "primary")
    else:
        flash("Vous êtes en train de modifier une annonce.", "primary")
    return render_template(
        GAME_FORM_TEMPLATE,
        game=game,
        systems=system_service.get_all(),
        vtts=vtt_service.get_all(),
        clone=True if "cloner" in request.path else False,
        defaults=resolve_game_form_defaults(game=game),
    )


@game_bp.route("/annonces/<slug>/brancher/", methods=["GET"])
@login_required
def get_branch_form(slug):
    """Get the form to branch a campaign into a quick replacement one-shot.

    Unlike "Cloner", this does NOT reuse the campaign's own data (name,
    description, restriction, classification, ambience, img, frequency…):
    the form starts exactly like a brand-new game (the creating user's own
    saved defaults, or the app-wide ones — ``game`` is simply not passed to
    the template), except ``defaults`` is pre-seeded with the structural
    bits worth carrying over — system, VTT (same table, same tools), type
    forced to one-shot, and party_size defaulted to the campaign's current
    headcount (not its own, likely larger, party_size).
    """
    payload = who()
    game = _get_game_if_authorized(payload, slug)
    blocked = _redirect_unless_branchable(game, slug)
    if blocked:
        return blocked

    systems = system_service.get_all()
    vtts = vtt_service.get_all()
    user = user_service.get_by_id(payload["user_id"])
    defaults = resolve_game_form_defaults(user=user, systems=systems, vtts=vtts)
    defaults.update(
        type="oneshot",
        system=game.system_id,
        vtt=game.vtt_id,
        # A one-off replacement table is GM-curated, not open self-registration.
        party_selection=True,
    )
    # Only override the resolved party_size (the user's own saved default, or
    # the app-wide default of 4) when the campaign actually has a headcount
    # to carry over — an empty campaign shouldn't shrink it down to 1.
    headcount = len(game.players)
    if headcount:
        defaults["party_size"] = headcount

    flash("Vous êtes en train de créer un one-shot ponctuel pour cette campagne.", "primary")
    return render_template(
        GAME_FORM_TEMPLATE,
        systems=systems,
        vtts=vtts,
        branch=True,
        branch_source_name=game.name,
        branch_source_slug=slug,
        defaults=defaults,
    )


@game_bp.route("/annonces/<slug>/brancher/", methods=["POST"])
@login_required
def create_branch_game(slug):
    """Create a quick replacement one-shot branched off a campaign.

    Creates the new one-shot as a draft, then immediately publishes it
    silently — resources (channel, role, first session) are created, but the
    game lands ``closed`` to registration and nothing is posted to the
    public announcements channel. This mirrors the plain creation form's
    "Ouvrir (sans publier)" action; the GM opens registration and/or
    publishes for real later, once ready. It matters for the roster step
    next regardless: resources must already exist for carried-over players
    to get real Discord channel access (``register_player`` grants it,
    bypassing the closed status via ``force=True``) rather than just a DB
    record.
    """
    payload = who()
    game = _get_game_if_authorized(payload, slug)
    blocked = _redirect_unless_branchable(game, slug)
    if blocked:
        return blocked

    data = request.values.to_dict()
    gm_id = _resolve_gm_id(payload, data)
    allow_past_date = data.get("confirm_past_date") == "1"

    try:
        new_game = game_service.create(data, gm_id)
    except GamePostingBlockedError:
        flash(_POSTING_BLOCKED_MESSAGE, "danger")
        return redirect(GAME_DETAILS_PATH.format(slug=slug))
    except QuestMasterError:
        logger.exception(f"Failed to branch game {slug} into a one-shot")
        flash("Une erreur est survenue pendant la création du one-shot.", "danger")
        return redirect(GAME_DETAILS_PATH.format(slug=slug))

    try:
        game_service.publish(
            new_game.slug,
            silent=True,
            user_id=payload["user_id"],
            allow_past_date=allow_past_date,
        )
    except PastDateError:
        # The draft is already saved; send the GM back to fix the date or confirm.
        flash(_PAST_DATE_MESSAGE, "warning")
        return redirect(url_for(GAME_EDIT_FORM_ROUTE, slug=new_game.slug))

    flash(f"One-shot « {new_game.name} » créé.", "success")
    return redirect(
        f"{GAME_DETAILS_PATH.format(slug=new_game.slug)}?{urlencode({'branch_from': slug})}"
    )


# ---------------------------------------------------------------------------
# Authorization helpers
# ---------------------------------------------------------------------------


def _get_game_if_authorized(payload, slug):
    """Return game if user is the game's GM or an admin, else raise.

    Args:
        payload: Auth payload (from ``who()``).
        slug: Slug of the game to load.

    Returns:
        The authorized Game instance.

    Raises:
        UnauthorizedError: If the caller is neither the game's GM nor an admin.
    """
    game = game_service.get_by_slug_or_404(slug)
    if game.gm_id != payload["user_id"] and not payload["is_admin"]:
        raise UnauthorizedError(
            "Only the game's GM or an admin may perform this operation.",
            action="game_authorized",
        )
    return game


def _redirect_unless_branchable(game, slug):
    """Redirect to the game details page unless the game may be branched.

    Branching into a quick one-shot only makes sense for a published
    campaign: a draft has no roster or Discord resources to branch off yet,
    and an archived campaign is already wrapped up. Branching a one-shot into
    another one-shot is also just "Cloner" with extra steps, hence the type
    restriction too.

    Args:
        game: Candidate source game.
        slug: Its slug (used as the redirect target on failure).

    Returns:
        A redirect Response if branching isn't allowed right now, else None.
    """
    if game.type != "campaign" or game.status in ("draft", "archived"):
        flash("Seule une campagne publiée peut être branchée en one-shot.", "danger")
        return redirect(GAME_DETAILS_PATH.format(slug=slug))
    return None
