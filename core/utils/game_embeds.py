"""Discord embed builders for game announcements and notifications.

This module provides functions to build Discord embed dictionaries for various
game events. The embed builders return (embed_dict, target_channel_id) tuples.

Usage:
    from core.services import DiscordService

    discord = DiscordService()
    discord.send_game_embed(game, embed_type="annonce")
"""

from dataclasses import dataclass
from datetime import datetime

from config.constants import (
    EMBED_COLOR_BLUE,
    EMBED_COLOR_DEFAULT,
    EMBED_COLOR_GREEN,
    EMBED_COLOR_RED,
    EMBED_COLOR_YELLOW,
    HUMAN_TIMEFORMAT,
    SESSION_REMINDER_HORIZON_HOURS,
)
from config.settings import Settings
from core.models import Game
from core.utils.timezone import format_local


@dataclass(frozen=True)
class EmbedDetails:
    """What a game embed tells beyond the game itself; each embed type reads its own.

    Attributes:
        start: Session start (session embeds).
        end: Session end (session embeds).
        player: The member concerned (register and alert embeds).
        old_start: Previous session start (edit-session).
        old_end: Previous session end (edit-session).
        alert_message: The report's text (alert).
        alert_context: What a game-page report is about (alert, see
            ``alert_context_fields``).
    """

    start: str | datetime | None = None
    end: str | datetime | None = None
    player: str | None = None
    old_start: str | datetime | None = None
    old_end: str | datetime | None = None
    alert_message: str | None = None
    alert_context: dict | None = None


# -----------------------------------------------------------------------------
# Internal helper functions
# -----------------------------------------------------------------------------


def player_mentions(game) -> str:
    """Return the mention string used to notify a game's players.

    Returns the dedicated role mention in role mode, otherwise mentions every
    registered player individually (direct-permission mode, where the game has no
    role).

    Args:
        game: Game instance.

    Returns:
        A Discord mention string (role mention or space-joined member mentions).
    """
    if game.role:
        return f"<@&{game.role}>"
    return " ".join(f"<@{player.id}>" for player in game.players)


def build_notify_content(game, message: str) -> str:
    """Build the Discord message content for the "Notifier" action.

    Kept short on purpose: the mentions alone can already run long in
    direct-permission games (no role, one mention per registered player), so the
    wrapper text around the GM's message must stay minimal to leave room under
    Discord's message length limit.

    Args:
        game: Game instance.
        message: Free-text message written by the GM.

    Returns:
        The full message content to send, ready for the Discord API.
    """
    game_url = f"{Settings.QUESTMASTER_BASE_URL}/annonces/{game.slug}/"
    return f"{player_mentions(game)}\n📣 **{game.name}**\n{message}\n🔗 {game_url}".strip()


def _build_restriction_message(game) -> str:
    """Return the formatted restriction message with tags."""
    restriction_icons = {
        "all": ":green_circle: Tout public",
        "16+": ":yellow_circle: 16+",
        "18+": ":red_circle: 18+",
    }

    base = restriction_icons.get(game.restriction, ":red_circle: 18+")
    if game.restriction_tags:
        base += f" {game.restriction_tags}"
    return base


def _build_embed_title(game) -> str:
    """Return the title with emoji and completion status."""
    title = game.name
    if game.status == "closed":
        title += " (complet)"

    if game.special_event:
        emoji = game.special_event.emoji or ""
        if emoji:
            title = f"{emoji} {title} {emoji}"

    return title


def _get_session_type(game) -> str:
    """Return session type display name."""
    if game.special_event:
        return f"Événement spécial : {game.special_event.name}"
    return "Campagne" if game.type == "campaign" else "OS"


def _build_embed_fields(game, session_type: str, restriction_msg: str) -> list:
    """Return list of embed fields, applying strikethrough if closed.

    The "Spectateur·ices" field (when the game is open to viewers) is added
    after the strikethrough pass and never struck through itself: a game
    closed to new players (full) can still be open to spectators, so that
    field must stay legible even when every other field is crossed out.
    """
    fields = [
        {"name": "MJ", "value": game.gm.name, "inline": True},
        {"name": "Système", "value": game.system.name, "inline": True},
        {"name": "Type de session", "value": session_type, "inline": True},
        {"name": "Date", "value": format_local(game.date, HUMAN_TIMEFORMAT), "inline": True},
        {"name": "Durée", "value": game.length, "inline": True},
        {"name": "Avertissement", "value": restriction_msg},
    ]

    if game.status == "closed":
        for field in fields:
            field["value"] = f"~~{field['value']}~~"

    if game.open_to_viewers:
        fields.append({"name": "Spectateur·ices", "value": "👀 Spectateur·ices bienvenu·es"})

    return fields


def build_annonce_components(game) -> list[dict]:
    """Build the link-button row shown below a game announcement embed.

    Displays a Discord link button pointing to the game's announcement page. An
    open game shows an "S'inscrire" button; a closed game shows a "Consulter"
    button pointing to the same page (registration is no longer possible, but the
    announcement stays reachable).

    Args:
        game: Game instance.

    Returns:
        A Discord ``components`` list with a single link button, labelled
        "S'inscrire" for open games and "Consulter" for closed ones.
    """
    from core.utils.discord_components import build_link_button_rows

    game_url = f"{Settings.QUESTMASTER_BASE_URL}/annonces/{game.slug}/"
    label = "Consulter" if game.status == "closed" else "S'inscrire"
    return build_link_button_rows([{"label": label, "url": game_url}])


def _get_embed_color(game) -> int:
    """Return integer color code for Discord embed."""
    if game.special_event and game.special_event.color:
        color = game.special_event.color
        if isinstance(color, str):
            color = color.lstrip("#")
            try:
                return int(color, 16)
            except ValueError:
                return EMBED_COLOR_DEFAULT
        return color

    return Game.COLORS.get(game.type, EMBED_COLOR_DEFAULT)


# -----------------------------------------------------------------------------
# Embed builder functions
# -----------------------------------------------------------------------------


def build_annonce_embed(game, **_) -> tuple[dict, str]:
    """Build a Discord embed for a game announcement.

    Args:
        game: Game instance.

    Returns:
        Tuple of (embed dict, target channel ID).
    """
    restriction_msg = _build_restriction_message(game)
    title = _build_embed_title(game)
    session_type = _get_session_type(game)
    fields = _build_embed_fields(game, session_type, restriction_msg)
    color = _get_embed_color(game)

    embed = {
        "title": title,
        "color": color,
        "fields": fields,
        "footer": {},
    }

    if game.img and game.img.startswith(("http://", "https://")):
        embed["image"] = {"url": game.img}

    from core.services.setting import SettingsService

    return embed, SettingsService().get("POSTS_CHANNEL_ID")


def build_annonce_details_embed(game, **_) -> tuple[dict, str]:
    """Build the initial channel message with GM reminders.

    Args:
        game: Game instance.

    Returns:
        Tuple of (embed dict, game channel ID).
    """
    game_url = f"{Settings.QUESTMASTER_BASE_URL}/annonces/{game.slug}"

    role_line = f"Le rôle associé est <@&{game.role}>.\n\n" if game.role else "\n"

    embed = {
        "title": "Tout est prêt.",
        "color": EMBED_COLOR_BLUE,
        "description": (
            f"<@{game.gm_id}> voici le salon pour ta partie {game.name} et voici le lien [vers l'annonce]({game_url}).\n"
            f"{role_line}"
            f"Quelques petits rappels :\n"
            f"- La partie doit être **organisée et jouée sur le serveur du Club JDR** (Cf. règlement).\n"
            f"- Notifie tes joueur·euses avec le bouton **Notifier** sur QuestMaster, et non pas avec `@everyone`, `@here` ou `@Joueur·euses`.\n"
            f"- N'hésite pas à programmer tes sessions **à l'avance**, avec le bouton **Ajouter une session** "
            f"sur l'annonce ou directement depuis ce salon avec `/ajouter-session` "
            f"(exemple : `/ajouter-session debut:10/09/2026 20:00`).\n"
            f"- Toutes les sessions **jouées** doivent être ajoutées dans QuestMaster au fur et à mesure.\n"
            f"- Le bouton **Signaler** sur QuestMaster ou la commande `/signaler` te permettent de contacter "
            f"les admins en cas de problème concernant la partie."
        ),
    }
    return embed, game.channel


def build_add_session_embed(game, start=None, end=None, **_) -> tuple[dict, str]:
    """Build embed notifying players of a new session.

    Args:
        game: Game instance.
        start: Session start datetime or formatted string.
        end: Session end datetime or formatted string.

    Returns:
        Tuple of (embed dict, game channel ID).
    """
    game_url = f"{Settings.QUESTMASTER_BASE_URL}/annonces/{game.slug}"

    embed = {
        "title": "Nouvelle session prévue",
        "color": EMBED_COLOR_GREEN,
        "description": (
            f"{player_mentions(game)}\nVotre MJ a ajouté une nouvelle session : du **{start}** au **{end}**\n\n"
            f"Pour ne pas l'oublier, pensez à l'ajouter à votre calendrier depuis "
            f"[l'annonce sur QuestMaster]({game_url}).\n"
            f"Si vous avez un empêchement, prévenez votre MJ en avance."
        ),
    }
    return embed, game.channel


def build_session_reminder_embed(game, start=None, end=None, **_) -> tuple[dict, str]:
    """Build embed reminding players of an imminent session.

    Args:
        game: Game instance.
        start: Session start datetime or formatted string.
        end: Session end datetime or formatted string.

    Returns:
        Tuple of (embed dict, game channel ID).
    """
    game_url = f"{Settings.QUESTMASTER_BASE_URL}/annonces/{game.slug}"

    embed = {
        "title": "Rappel de session",
        "color": EMBED_COLOR_YELLOW,
        "description": (
            f"{player_mentions(game)}\nVotre prochaine session commence dans moins de "
            f"{SESSION_REMINDER_HORIZON_HOURS}h : du **{start}** au **{end}**.\n\n"
            f"Retrouvez tous les détails sur [l'annonce QuestMaster]({game_url})."
        ),
    }
    return embed, game.channel


def build_edit_session_embed(game, start=None, old_start=None, **_) -> tuple[dict, str]:
    """Build embed notifying players of a rescheduled session.

    Args:
        game: Game instance.
        start: New session start datetime or formatted string.
        old_start: Previous session start for comparison.

    Returns:
        Tuple of (embed dict, game channel ID).
    """
    embed = {
        "title": "Session modifiée",
        "color": EMBED_COLOR_YELLOW,
        "description": (
            f"{player_mentions(game)}\nVotre MJ a modifié la session ~~du {old_start}~~\n"
            f"La session a été décalée au **{start}**\n"
            f"Pensez à mettre à jour votre calendrier."
        ),
    }
    return embed, game.channel


def build_delete_session_embed(game, start=None, end=None, **_) -> tuple[dict, str]:
    """Build embed notifying players of a cancelled session.

    Args:
        game: Game instance.
        start: Cancelled session start datetime or formatted string.
        end: Cancelled session end datetime or formatted string.

    Returns:
        Tuple of (embed dict, game channel ID).
    """
    embed = {
        "title": "Session annulée",
        "color": EMBED_COLOR_RED,
        "description": (
            f"{player_mentions(game)}\nVotre MJ a annulé la session du **{start}** au **{end}**\n"
            f"Pensez à l'enlever de votre calendrier."
        ),
    }
    return embed, game.channel


def build_register_embed(game, player=None, **_) -> tuple[dict, str]:
    """Build embed notifying the channel of a new player registration.

    Args:
        game: Game instance.
        player: Discord user ID of the registered player.

    Returns:
        Tuple of (embed dict, game channel ID).
    """
    embed = {
        "title": "Nouvelle inscription",
        "color": EMBED_COLOR_BLUE,
        "description": f"<@{player}> s'est inscrit. Bienvenue :wave:",
    }
    return embed, game.channel


def alert_context_fields(context: dict) -> list[dict]:
    """The embed fields that put a game-page report in context for the admins.

    The reason is the embed's title and the reporter's role sits by their
    mention in the description, so neither is a field.

    Args:
        context: Optional keys ``target_id`` and ``target_role`` (the person
            the report is about), ``session_start`` (aware datetime of the
            session concerned).

    Returns:
        The fields, in reading order; none for an empty context.
    """
    fields = []
    if context.get("target_id"):
        value = f"<@{context['target_id']}> ({context['target_role']})"
        fields.append({"name": "Personne concernée", "value": value, "inline": False})
    if context.get("session_start"):
        stamp = int(context["session_start"].timestamp())
        fields.append({"name": "Session concernée", "value": f"<t:{stamp}:F>", "inline": False})
    return fields


def _alert_title(context: dict) -> str:
    return f"Signalement : {context['reason']}" if context.get("reason") else "Signalement"


def build_alert_embed(
    game, player=None, alert_message=None, alert_context=None, **_
) -> tuple[dict, str]:
    """Build embed reporting an alert from a game participant.

    Args:
        game: Game instance.
        player: Discord user ID of the reporting player.
        alert_message: The alert message content.
        alert_context: What the report is about (see ``alert_context_fields``), if
            it came with any.

    Returns:
        Tuple of (embed dict, admin channel ID).
    """
    context = alert_context or {}
    game_url = f"{Settings.QUESTMASTER_BASE_URL}/annonces/{game.slug}"
    fields = alert_context_fields(context)
    reporter = f"<@{player}> ({context['role']})" if context.get("role") else f"<@{player}>"

    embed = {
        "title": _alert_title(context),
        "color": EMBED_COLOR_RED,
        "description": (
            f"**Signalement de {reporter} :**\n{alert_message}\n"
            f"**Salon :**\n<#{game.channel}>\n"
            f"**Annonce :**\n{game_url}\n"
        ),
    }
    if fields:
        embed["fields"] = fields
    from core.services.setting import SettingsService

    return embed, SettingsService().get("ADMIN_CHANNEL_ID")
