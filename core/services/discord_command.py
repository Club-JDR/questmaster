"""Discord slash-command dispatch service.

Executes QuestMaster actions requested through Discord HTTP interactions
(slash commands, and the button ending a campaign's pause), reusing the existing
services so no business logic is duplicated. The caller's identity comes from the
Ed25519-signed interaction payload; the game is resolved from the channel the command
was run in.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from flask import Flask

from config.constants import (
    AGE_BRACKET_LABELS,
    AGE_BRACKET_MINOR,
    ALERT_MESSAGE_MAX_LENGTH,
    DISCORD_MESSAGE_MAX_LENGTH,
    DISCORD_RESUME_BUTTON_ID,
    GAME_STATUS_LABELS,
    INFRACTION_SEVERITY_NOTE,
    INFRACTION_SEVERITY_REMINDER,
    RULES_GENERAL,
    RULES_GM,
    TODO_TITLE_MAX_LENGTH,
    USER_PLACEHOLDER_NAME,
)
from config.settings import Settings
from core.exceptions import (
    DiscordAPIError,
    DuplicateRegistrationError,
    NotFoundError,
    PastDateError,
    QuestMasterError,
    RateLimitedError,
    SessionConflictError,
    UnauthorizedError,
    ValidationError,
)
from core.models import Game, Infraction, User
from core.permissions import GM_ROLE_GRANT, MEMBER_WELCOME
from core.services.age_bracket import AgeBracketService
from core.services.discord import DiscordService
from core.services.game import AlertDetails, GameService
from core.services.game_pause import GamePauseService
from core.services.game_session import GameSessionService, SessionChange
from core.services.gm_role import GmRoleService
from core.services.moderation import ModerationService
from core.services.rate_limit import ALERT_LIMIT, RateLimitService
from core.services.setting import SettingsService
from core.services.todo import TodoDraft, TodoReport, TodoService, report_title
from core.services.user import UserService
from core.utils.discord_interaction import form_values, parse_day
from core.utils.rules_message import article_name, rules_url, sanction_name, time_name
from core.utils.scheduling import resolve_session_end
from core.utils.timezone import format_human, format_local, now_utc, to_utc
from core.utils.welcome_modal import WELCOME_FORM_ID

logger = logging.getLogger(__name__)

# Bounded worker pool for async command execution — each worker holds one DB
# connection for the duration of a command, and runs in the same gunicorn
# worker process as regular HTTP request threads. entrypoint.sh runs
# --threads=4 (gthread) against SQLALCHEMY_ENGINE_OPTIONS's pool_size=3 +
# max_overflow=2 (5 connections/process) on the small prod host, so request
# threads alone can already claim 4 of those 5; kept at 1 so a slash-command
# burst queues instead of adding meaningful extra contention on top of that.
# An unbounded thread-per-command approach would be worse still — no cap at
# all on how many connections a burst could try to claim at once.
_MAX_CONCURRENT_COMMANDS = 1
_command_executor = ThreadPoolExecutor(
    max_workers=_MAX_CONCURRENT_COMMANDS, thread_name_prefix="discord-command"
)

# User-facing strings (French — service exceptions never leak to Discord)
MSG_NOT_A_GAME_CHANNEL = "Ce salon n'est pas associé à une partie."
MSG_NOT_PARTICIPANT = "Vous n'êtes pas autorisé·e à effectuer cette action pour cette partie."
MSG_NOT_GM = "Seul·e le·a MJ de l'annonce peut faire cette opération."
MSG_NOT_ADMIN = "Seul·es les admins peuvent faire cette opération."
MSG_UNKNOWN_COMMAND = "Commande inconnue."
MSG_GENERIC_ERROR = "Une erreur est survenue."
MSG_ALERT_SENT = "Signalement effectué."
MSG_ALERT_TOO_LONG = (
    f"Message trop long : {ALERT_MESSAGE_MAX_LENGTH} caractères au maximum. "
    "Le signalement n'a pas été envoyé."
)
MSG_ALERT_BAD_TARGET = (
    "La personne concernée doit être le·a MJ ou un·e joueur·euse de la partie, "
    "et pas vous. Le signalement n'a pas été envoyé."
)
MSG_PLAYERS_NOTIFIED = "Joueur·euses notifié·es."
MSG_SESSION_ADDED = "Session ajoutée."
MSG_SESSION_EDITED = "Session modifiée."
MSG_SESSION_DELETED = "Session supprimée."
MSG_SESSION_NOT_FOUND = "Aucune session ne commence à cette date."
MSG_EMPTY_NOTIFICATION = "Le message de notification est vide."
MSG_NOTIFICATION_NO_CHANNEL = "Cette annonce n'a pas de salon Discord associé."
MSG_NOTIFICATION_TOO_LONG = (
    "Le message est trop long une fois les mentions des joueur·euses ajoutées. "
    "Raccourcissez-le et réessayez."
)
MSG_BAD_DATE_FORMAT = "Format de date invalide. Utilisez JJ/MM/AAAA HH:MM."
MSG_BAD_DURATION_FORMAT = "Format de durée invalide. Utilisez par exemple 3h ou 2h30."
MSG_INVALID_SESSION_DATES = (
    "Dates de session invalides : la fin doit suivre le début "
    "et la session ne peut excéder 24 heures."
)
MSG_SESSION_CONFLICT = "Cette session chevauche une session existante."
MSG_PLAYER_REGISTERED = "Joueur·euse inscrit·e."
MSG_PLAYER_UNREGISTERED = "Joueur·euse désinscrit·e."
MSG_PLAYER_ALREADY_REGISTERED = "Cette personne est déjà inscrite à cette partie."
MSG_PLAYER_NOT_REGISTERED = "Cette personne n'est pas inscrite à cette partie."
MSG_NOT_A_PLAYER = "Cette personne n'est pas un·e joueur·euse sur le Discord."
MSG_GM_CANNOT_REGISTER = "Le·a MJ ne peut pas être inscrit·e à sa propre partie."
MSG_GAME_FULL = "La partie est complète."
MSG_GAME_OPENED_OK = "Annonce ouverte aux inscriptions."
MSG_GAME_CLOSED_OK = "Annonce fermée aux inscriptions."
MSG_NOT_CLOSED = "Cette annonce n'est pas fermée aux inscriptions."
MSG_NOT_OPEN = "Cette annonce n'est pas ouverte aux inscriptions."
MSG_ALREADY_PUBLISHED = "Cette annonce est déjà publiée."
MSG_GAME_PUBLISHED = "Annonce publiée : elle sera postée dans quelques secondes."
MSG_REGISTRATIONS_CLOSED = (
    "Les inscriptions sont fermées : ouvrez-les avec `/ouvrir` avant de publier."
)
MSG_PUBLISH_PENDING = "La publication de cette annonce est déjà en cours."
MSG_GM_RULES_NOT_ACCEPTED = (
    "Le ou la MJ de la partie doit d'abord accepter le règlement des MJ : {url}"
)
MSG_PAST_DATE = (
    "La date de la partie est dans le passé. Modifiez la date ou publiez "
    "depuis le site pour confirmer."
)
MSG_RATE_LIMITED = "Trop de messages en peu de temps. Réessayez dans quelques minutes."
MSG_NO_BADGES = "Aucun badge pour ce membre."
MSG_NO_AGENDA = "Aucune session à venir."
MSG_NO_INFRACTIONS = "Aucune infraction pour ce membre."
MSG_EMPTY_REASON = "La raison de l'infraction est vide."
MSG_BAD_MESSAGE_LINK = (
    "Le lien doit être une adresse https://. L'infraction n'a pas été enregistrée."
)
MSG_UNKNOWN_ARTICLE = (
    "Cet article n'est pas dans le règlement en vigueur : choisissez-en un dans la liste "
    "proposée. L'infraction n'a pas été enregistrée."
)
MSG_SANCTION_PLANNED = (
    "Tableau des sanctions : c'est la {time} pour ce manquement, il prévoit **{sanction}**. "
    "Avertissements reçus avant celui-ci : {warnings}."
)
MSG_TODO_CREATED = "Tâche créée : elle arrive dans le salon des admins."
MSG_BAD_DAY_FORMAT = "Format de date invalide. Utilisez JJ/MM/AAAA."
MSG_TODO_INVALID = (
    f"Il faut un titre de {TODO_TITLE_MAX_LENGTH} caractères au maximum. "
    "La tâche n'a pas été créée."
)
MSG_PAUSED = "Campagne en pause : le salon en est informé dans quelques secondes."
MSG_RESUMED = "La campagne reprend : le salon en est informé dans quelques secondes."
MSG_NOT_PAUSED = "Cette campagne n'est pas en pause."
MSG_NOT_A_CAMPAIGN = "Seule une campagne peut être mise en pause."
MSG_PAUSE_DATE_PAST = "La date de reprise doit être dans le futur."
MSG_NOT_A_HOST = (
    "Seul·es les admins et les personnes qui accueillent peuvent faire cette opération."
)
MSG_WELCOME_NOT_HERE = (
    "Cette personne n'est pas (ou plus) sur le serveur. Rien n'a été enregistré."
)
MSG_WELCOME_BOT = "C'est un bot : rien n'a été enregistré."
MSG_WELCOME_SELF = "Vous ne pouvez pas vous accueillir vous-même."
MSG_WELCOME_RULES_TO_ACCEPT = (
    "<@{member}> n'a pas encore accepté le règlement : le bouton « J'accepte le règlement » est "
    "sous le règlement, dans {channel}. Sans cela, pas d'inscription aux parties."
)
MSG_WELCOME_NOTHING_POSTED = (
    "Rien n'a été posté : à vous de lui souhaiter la bienvenue, avec vos mots."
)
MSG_WELCOME_NO_HELPLINE = (
    "⚠️ Le salon « téléphone rouge » n'est pas réglé (Administration › Paramètres) : il ne "
    "lui est pas ouvert. Réglez-le, puis relancez la commande."
)
MSG_GM_ROLE_GIVEN = "Vous recevez le rôle MJ dans quelques secondes."
MSG_GM_ROLE_ASKED = (
    "Votre demande est transmise aux admins. Si elle est acceptée, le rôle MJ apparaîtra sur "
    "votre profil Discord."
)
MSG_GM_ROLE_BOT = "C'est un bot : le rôle n'a pas été donné."
MSG_GM_ROLE_NOT_HERE = "Cette personne n'est pas (ou plus) sur le serveur."
MSG_GM_ROLE_REFUSED = {
    "NOT_A_PLAYER": "Il faut d'abord le rôle joueur·euse : demandez-le aux admins.",
    "ALREADY_GM": "Vous avez déjà le rôle MJ.",
    "GM_ROLE_GIVEN_ONLY": "Le rôle MJ est donné par les admins : demandez-le-leur.",
    "GM_ROLE_PENDING": "Votre demande est déjà transmise : les admins vont y répondre.",
}
MSG_GM_ROLE_REFUSED_FOR = {
    "GM_ROLE_NOT_GRANTER": (
        "Seul·es les admins et les personnes qui en ont le droit peuvent donner le rôle MJ. "
        "Pour vous-même, lancez `/role-mj` sans membre."
    ),
    "NOT_A_PLAYER": "Cette personne n'a pas le rôle joueur·euse : donnez-le-lui d'abord.",
    "ALREADY_GM": "Cette personne a déjà le rôle MJ.",
}

# Input formats documented in the slash-command option descriptions
SLASH_DATE_FORMAT = "%d/%m/%Y %H:%M"

# Duration option forms: "3h", "2h30", "2", "2.5" (comma accepted as decimal separator)


class _CommandInputError(ValueError):
    """Invalid user input in a command option, carrying the French reply."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class DiscordCommandService:
    """Dispatch Discord slash commands to QuestMaster actions.

    Resolves the invoking user and the game (from the interaction channel),
    enforces the same GM/admin/participant rules as the API, and calls
    the existing services. All replies are French strings destined for
    ephemeral Discord messages.
    """

    INLINE_COMMANDS = {"info", "badges", "mon-agenda"}

    # Commands that also work outside a game channel (game becomes None)
    CHANNEL_OPTIONAL_COMMANDS = {
        "signaler",
        "avertir",
        "infractions",
        "todo",
        "accueillir",
        "role-mj",
    }

    # Buttons of the bot's messages, by ``custom_id``: the command each one runs
    BUTTON_COMMANDS = {DISCORD_RESUME_BUTTON_ID: "reprendre"}
    # Forms the bot opens, by ``custom_id``: the command each one runs once sent
    FORM_COMMANDS = {WELCOME_FORM_ID: "accueillir"}

    def __init__(
        self,
        game_service=None,
        session_service=None,
        discord_service=None,
        user_service=None,
        moderation_service=None,
        todo_service=None,
        pause_service=None,
        age_service=None,
        gm_role_service=None,
    ):
        self.games = game_service or GameService()
        self.sessions = session_service or GameSessionService()
        self.discord = discord_service or DiscordService()
        self.users = user_service or UserService()
        self.moderation = moderation_service or ModerationService()
        self.todos = todo_service or TodoService()
        self.pauses = pause_service or GamePauseService()
        self.ages = age_service or AgeBracketService()
        self.gm_roles = gm_role_service or GmRoleService()
        self.rate_limits = RateLimitService()
        self.rules = self.games.rules

    # -------------------------------------------------------------------------
    # Entry points (called by the interactions blueprint)
    # -------------------------------------------------------------------------

    def is_inline(self, payload: dict) -> bool:
        """Tell whether a command is answered inline in the HTTP response.

        Args:
            payload: The interaction payload from Discord.

        Returns:
            True for fast read-only commands (no deferred ack needed).
        """
        return payload.get("data", {}).get("name") in self.INLINE_COMMANDS

    def is_button(self, payload: dict) -> bool:
        """Tell whether a clicked button runs a command.

        Args:
            payload: The interaction payload from Discord.

        Returns:
            True for a button of ``BUTTON_COMMANDS``.
        """
        return payload.get("data", {}).get("custom_id") in self.BUTTON_COMMANDS

    def is_form(self, payload: dict) -> bool:
        """Tell whether a sent form runs a command.

        Args:
            payload: The interaction payload from Discord.

        Returns:
            True for a form of ``FORM_COMMANDS``.
        """
        return payload.get("data", {}).get("custom_id") in self.FORM_COMMANDS

    def handle_inline(self, payload: dict) -> str:
        """Execute an inline (read-only) command and return its message text.

        Args:
            payload: The interaction payload from Discord.

        Returns:
            French message text for the ephemeral reply.
        """
        name = payload.get("data", {}).get("name")
        if name == "badges":
            return self._handle_badges(payload)
        if name == "mon-agenda":
            return self._handle_agenda(payload)
        if name != "info":
            return MSG_UNKNOWN_COMMAND
        game = self._resolve_game(payload)
        if game is None:
            return MSG_NOT_A_GAME_CHANNEL
        return self._game_summary(game)

    def dispatch_async(self, app: Flask, payload: dict) -> None:
        """Queue a mutating command onto the bounded worker pool, then follow up.

        Args:
            app: The real Flask app object (not a proxy) whose context the
                background worker pushes for DB and config access.
            payload: The interaction payload from Discord.
        """
        _command_executor.submit(self._run_in_context, app, payload)

    def _run_in_context(self, app, payload: dict) -> None:
        """Execute a command inside an app context and send the follow-up."""
        with app.app_context():
            try:
                content = self._execute(payload)
            except QuestMasterError:
                logger.exception("Discord command failed")
                content = MSG_GENERIC_ERROR
            except Exception:
                logger.exception("Discord command failed unexpectedly")
                content = MSG_GENERIC_ERROR
            try:
                self.discord.send_interaction_followup(
                    app.config["DISCORD_APP_ID"], payload["token"], content
                )
            except DiscordAPIError:
                logger.exception("Failed to send Discord interaction follow-up")

    # -------------------------------------------------------------------------
    # Dispatch
    # -------------------------------------------------------------------------

    def _execute(self, payload: dict) -> str:
        """Resolve user + game and run the matching command handler.

        Args:
            payload: The interaction payload from Discord.

        Returns:
            French message text for the ephemeral follow-up.
        """
        handlers = {
            "signaler": self._handle_alert,
            "notifier": self._handle_notify,
            "ajouter-session": self._handle_add_session,
            "editer-session": self._handle_edit_session,
            "supprimer-session": self._handle_delete_session,
            "inscrire": self._handle_register,
            "desinscrire": self._handle_unregister,
            "ouvrir": self._handle_open,
            "fermer": self._handle_close,
            "publier": self._handle_publish,
            "pause": self._handle_pause,
            "reprendre": self._handle_resume,
            "avertir": self._handle_warn,
            "infractions": self._handle_infractions,
            "todo": self._handle_todo,
            "accueillir": self._handle_welcome,
            "role-mj": self._handle_gm_role,
        }
        data = payload.get("data", {})
        custom_id = data.get("custom_id")
        name = (
            data.get("name")
            or self.BUTTON_COMMANDS.get(custom_id)
            or self.FORM_COMMANDS.get(custom_id)
        )
        handler = handlers.get(name)
        if handler is None:
            return MSG_UNKNOWN_COMMAND

        game = self._resolve_game(payload)
        if game is None and name not in self.CHANNEL_OPTIONAL_COMMANDS:
            return MSG_NOT_A_GAME_CHANNEL
        user = self._resolve_user(payload)
        try:
            return handler(game, user, payload)
        except RateLimitedError:
            return MSG_RATE_LIMITED

    # -------------------------------------------------------------------------
    # Command handlers (mirror the API, reuse the same services)
    # -------------------------------------------------------------------------

    def _handle_alert(self, game: Game | None, user: User, payload: dict) -> str:
        """``/signaler`` — report a problem to the admins, as a task of their todo.

        Inside a game channel the alert references the game (participants
        only) and goes through ``GameService.send_alert``, as the web alert
        button does: the optional ``motif``, ``personne`` and ``session`` are
        checked against the game there. Anywhere else a general report carries
        the caller, the message, the reason and the person.
        """
        message = self._option(payload, "message")
        if len(message) > ALERT_MESSAGE_MAX_LENGTH:
            return MSG_ALERT_TOO_LONG
        reason = self._option(payload, "motif")
        if game is None:
            self.rate_limits.hit(ALERT_LIMIT, user.id)
            target_id = self._option(payload, "personne")
            self.todos.report(TodoReport(report_title(reason), message, user.id, target_id))
            return MSG_ALERT_SENT
        if not self._is_participant(game, user):
            return MSG_NOT_PARTICIPANT
        try:
            details = self._alert_details(game, payload, reason)
            self.games.send_alert(game.slug, message, user.id, details)
        except _CommandInputError as exc:
            return exc.message
        except ValidationError as exc:
            return MSG_ALERT_BAD_TARGET if exc.field == "target_id" else MSG_GENERIC_ERROR
        return MSG_ALERT_SENT

    def _alert_details(self, game: Game, payload: dict, reason: str | None) -> AlertDetails:
        """Read ``/signaler``'s reason, person and session options.

        Args:
            game: The game of the channel.
            payload: The interaction payload from Discord.
            reason: The ``motif`` option, if given.

        Returns:
            What the report is about, for ``GameService.send_alert``.

        Raises:
            _CommandInputError: A session date badly written or matching no session.
        """
        session_id = None
        raw_session = self._option(payload, "session")
        if raw_session:
            session = self._find_session(game, self._parse_datetime(raw_session))
            if session is None:
                raise _CommandInputError(MSG_SESSION_NOT_FOUND)
            session_id = session.id
        return AlertDetails(reason, self._option(payload, "personne"), session_id)

    def _handle_notify(self, game: Game, user: User, payload: dict) -> str:
        """``/notifier`` — ping the game's players via GameService."""
        if not self._is_gm_or_admin(game, user):
            return MSG_NOT_GM
        message = self._option(payload, "message")
        try:
            self.games.notify_players(game.slug, message, user_id=user.id)
        except ValidationError as e:
            if e.code == "MESSAGE_TOO_LONG":
                return MSG_NOTIFICATION_TOO_LONG
            if e.field == "channel":
                return MSG_NOTIFICATION_NO_CHANNEL
            return MSG_EMPTY_NOTIFICATION
        return MSG_PLAYERS_NOTIFIED

    def _handle_add_session(self, game: Game, user: User, payload: dict) -> str:
        """``/ajouter-session`` — create a session and post the embed.

        The end is given as ``fin`` (datetime) or ``duree`` (duration); when
        both are omitted it defaults to the game's configured session length.
        """
        if not self._is_gm_or_admin(game, user):
            return MSG_NOT_GM
        try:
            start = self._parse_datetime(self._option(payload, "debut", ""))
            end = self._resolve_end(payload, start, timedelta(hours=float(game.session_length)))
        except _CommandInputError as exc:
            return exc.message

        try:
            self.sessions.create(game, start, end, SessionChange(notify=True, actor_id=user.id))
        except ValidationError:
            return MSG_INVALID_SESSION_DATES
        except SessionConflictError:
            return MSG_SESSION_CONFLICT

        logger.info(f"Session {start}/{end} created for Game {game.id} via slash command")
        return MSG_SESSION_ADDED

    def _handle_edit_session(self, game: Game, user: User, payload: dict) -> str:
        """``/editer-session`` — reschedule the session starting at ``debut``.

        The new end is given as ``nouvelle_fin`` (datetime) or ``duree``
        (duration); when both are omitted the session keeps its current
        duration.
        """
        if not self._is_gm_or_admin(game, user):
            return MSG_NOT_GM
        try:
            current_start = self._parse_datetime(self._option(payload, "debut", ""))
        except _CommandInputError as exc:
            return exc.message

        session = self._find_session(game, current_start)
        if session is None:
            return MSG_SESSION_NOT_FOUND

        try:
            new_start = self._parse_datetime(self._option(payload, "nouveau_debut", ""))
            new_end = self._resolve_end(
                payload, new_start, session.end - session.start, end_option="nouvelle_fin"
            )
        except _CommandInputError as exc:
            return exc.message

        try:
            self.sessions.update(
                session, new_start, new_end, SessionChange(notify=True, actor_id=user.id)
            )
        except ValidationError:
            return MSG_INVALID_SESSION_DATES
        except SessionConflictError:
            return MSG_SESSION_CONFLICT

        logger.info(f"Session {session.id} of Game {game.id} updated via slash command")
        return MSG_SESSION_EDITED

    def _handle_delete_session(self, game: Game, user: User, payload: dict) -> str:
        """``/supprimer-session`` — remove the session starting at ``debut``."""
        if not self._is_gm_or_admin(game, user):
            return MSG_NOT_GM
        try:
            start = self._parse_datetime(self._option(payload, "debut", ""))
        except _CommandInputError as exc:
            return exc.message

        session = self._find_session(game, start)
        if session is None:
            return MSG_SESSION_NOT_FOUND

        session_id = session.id
        self.sessions.delete(session, notify=True, actor_id=user.id)
        logger.info(f"Session {session_id} of Game {game.id} removed via slash command")
        return MSG_SESSION_DELETED

    def _handle_register(self, game: Game, user: User, payload: dict) -> str:
        """``/inscrire <membre>`` — GM/admin registers a member to the game.

        The web "add player" flow (``GameService.add_player``): the target must
        hold the Discord player role, and the GM/admin registration bypasses
        capacity, status and schedule checks, exactly as on the website.
        """
        if not self._is_gm_or_admin(game, user):
            return MSG_NOT_GM
        target_id = str(self._option(payload, "membre") or "")
        try:
            self.games.add_player(game.slug, target_id)
        except DuplicateRegistrationError:
            return MSG_PLAYER_ALREADY_REGISTERED
        except ValidationError as e:
            # GAME_ARCHIVED cannot happen here: an archived game has no channel left.
            messages = {
                "GM_CANNOT_REGISTER": MSG_GM_CANNOT_REGISTER,
                "NOT_A_PLAYER": MSG_NOT_A_PLAYER,
            }
            if e.code not in messages:
                raise
            return messages[e.code]
        return MSG_PLAYER_REGISTERED

    def _handle_unregister(self, game: Game, user: User, payload: dict) -> str:
        """``/desinscrire <membre>`` — GM/admin removes a member from the game."""
        if not self._is_gm_or_admin(game, user):
            return MSG_NOT_GM
        target_id = str(self._option(payload, "membre") or "")
        if not self.games.is_player(game, target_id):
            return MSG_PLAYER_NOT_REGISTERED
        self.games.unregister_player(game.slug, target_id)
        return MSG_PLAYER_UNREGISTERED

    def _handle_open(self, game: Game, user: User, payload: dict) -> str:
        """``/ouvrir`` — reopen a closed game to registrations."""
        if not self._is_gm_or_admin(game, user):
            return MSG_NOT_GM
        if game.status != "closed":
            return MSG_NOT_CLOSED
        self.games.reopen(game.slug, user_id=user.id)
        return MSG_GAME_OPENED_OK

    def _handle_close(self, game: Game, user: User, payload: dict) -> str:
        """``/fermer`` — close an open game to registrations."""
        if not self._is_gm_or_admin(game, user):
            return MSG_NOT_GM
        if game.status != "open":
            return MSG_NOT_OPEN
        self.games.close(game.slug, user_id=user.id)
        return MSG_GAME_CLOSED_OK

    def _handle_publish(self, game: Game, user: User, payload: dict) -> str:
        """``/publier`` — publish this channel's unpublished announcement.

        Covers games whose channel exists but whose announcement was never
        posted (e.g. a silent publish). A pure draft has no channel yet, so
        it can only be published from the website.
        """
        if not self._is_gm_or_admin(game, user):
            return MSG_NOT_GM
        try:
            self.games.publish(game.slug, user_id=user.id)
        except PastDateError:
            return MSG_PAST_DATE
        except ValidationError as exc:
            if exc.code == "PUBLISH_PENDING":
                return MSG_PUBLISH_PENDING
            if exc.code == "REGISTRATIONS_CLOSED":
                return MSG_REGISTRATIONS_CLOSED
            if exc.code == "GM_RULES_NOT_ACCEPTED":
                return MSG_GM_RULES_NOT_ACCEPTED.format(url=rules_url(RULES_GM))
            return MSG_GAME_FULL if exc.field == "party_size" else MSG_ALREADY_PUBLISHED
        return MSG_GAME_PUBLISHED

    def _handle_pause(self, game: Game, user: User, payload: dict) -> str:
        """``/pause [jusquau]`` — pause the campaign, or change its return day."""
        if not self._is_gm_or_admin(game, user):
            return MSG_NOT_GM
        try:
            until = self._parse_day(self._option(payload, "jusquau"))
            self.pauses.pause(game.slug, until, user_id=user.id)
        except _CommandInputError as exc:
            return exc.message
        except ValidationError as exc:
            messages = {
                "NOT_A_CAMPAIGN": MSG_NOT_A_CAMPAIGN,
                "INVALID_PAUSE_DATE": MSG_PAUSE_DATE_PAST,
            }
            if exc.code not in messages:
                raise
            return messages[exc.code]
        return MSG_PAUSED

    def _handle_resume(self, game: Game, user: User, payload: dict) -> str:
        """``/reprendre``, or the button under the pause's message — resume the campaign."""
        if not self._is_gm_or_admin(game, user):
            return MSG_NOT_GM
        if game.paused_at is None:
            return MSG_NOT_PAUSED
        self.pauses.resume(game.slug, user_id=user.id)
        return MSG_RESUMED

    def _handle_badges(self, payload: dict) -> str:
        """``/badges [membre]`` — list a member's trophies (caller by default)."""
        member = payload.get("member") or {}
        caller = member.get("user") or payload.get("user") or {}
        target_id = str(self._option(payload, "membre") or caller.get("id", ""))
        try:
            user = self.users.get_by_id(target_id)
        except NotFoundError:
            return MSG_NO_BADGES
        summary = user.trophy_summary
        if not summary:
            return MSG_NO_BADGES
        lines = [f"**Badges de {user.name}**"]
        lines += [f"- {t['name']} ×{t['quantity']}" for t in summary]
        return "\n".join(lines)

    def _handle_agenda(self, payload: dict) -> str:
        """``/mon-agenda`` — list the caller's upcoming sessions.

        Reuses the exact data behind the website's "Mon agenda" dashboard
        panel, covering all three roles a member can hold on a game (MJ,
        joueur·euse, spectateur·ice).
        """
        from core.services.stats import StatsService

        member = payload.get("member") or {}
        caller = member.get("user") or payload.get("user") or {}
        user_id = str(caller.get("id", ""))
        if not user_id:
            return MSG_GENERIC_ERROR

        agenda_limit = SettingsService().get_dashboard_agenda_limit()
        upcoming = StatsService().get_dashboard_stats(user_id, agenda_limit)["agenda"]["upcoming"]
        if not upcoming:
            return MSG_NO_AGENDA

        lines = ["**Vos prochaines sessions**"]
        length = len(lines[0])
        # Keep room for the "… et N de plus" note added when the list is cut.
        budget = DISCORD_MESSAGE_MAX_LENGTH - 40
        shown = 0
        for row in upcoming:
            line = self._format_agenda_row(row)
            if length + 1 + len(line) > budget:
                break
            lines.append(line)
            length += 1 + len(line)
            shown += 1
        if shown < len(upcoming):
            lines.append(f"… et {len(upcoming) - shown} de plus")
        return "\n".join(lines)

    @staticmethod
    def _format_agenda_row(row: dict) -> str:
        """Build one line of the ``/mon-agenda`` summary.

        Args:
            row: Agenda row dict from ``StatsService`` (dow/day/month/time/
                name/role, see ``StatsService._session_row``).

        Returns:
            ``- dow day month time — name (role)``.
        """
        return (
            f"- {row['dow']} {row['day']} {row['month']} {row['time']} — "
            f"{row['name']} ({row['role']})"
        )

    def _handle_warn(self, game: Game | None, user: User, payload: dict) -> str:
        """``/avertir <membre> <raison> [gravite] [article] [lien]`` — record an infraction.

        Admin-only, usable in any channel. Records the infraction through
        ``ModerationService`` exactly as the admin "Modération" page does;
        nothing is posted publicly and the target is not notified.
        """
        if not user.is_admin:
            return MSG_NOT_ADMIN
        target = self._resolve_target_member(payload)
        severity = int(self._option(payload, "gravite", INFRACTION_SEVERITY_REMINDER))
        article_id, breach_id = self._cited(payload)
        try:
            plan = (
                self.moderation.planned_sanction(target.id, article_id, breach_id)
                if breach_id
                else None
            )
            infraction = self.moderation.create(
                target.id,
                {
                    "reason": self._option(payload, "raison", ""),
                    "severity": severity,
                    "rule_article_id": article_id,
                    "rule_breach_id": breach_id,
                    "message_link": self._option(payload, "lien"),
                    "admin_id": user.id,
                },
            )
        except ValidationError as exc:
            messages = {
                "reason": MSG_EMPTY_REASON,
                "message_link": MSG_BAD_MESSAGE_LINK,
                "rule_article_id": MSG_UNKNOWN_ARTICLE,
                "rule_breach_id": MSG_UNKNOWN_ARTICLE,
            }
            return messages.get(exc.field, MSG_GENERIC_ERROR)
        total = len(self.moderation.list_for_user(target.id))
        kind = "Note" if infraction.severity == INFRACTION_SEVERITY_NOTE else "Infraction"
        reply = (
            f"{kind} enregistrée pour <@{target.id}> — "
            f"{infraction.severity_label} ({total} au total)."
        )
        if plan is None:
            return reply
        planned = MSG_SANCTION_PLANNED.format(
            time=time_name(plan.occurrence),
            sanction=sanction_name(plan.step),
            warnings=plan.warnings,
        )
        return f"{reply}\n{planned}"

    def _cited(self, payload: dict) -> tuple[int | None, str | None]:
        """``/avertir``'s ``article``: an article's id, or ``<article id>:<breach id>``.

        Args:
            payload: The interaction.

        Returns:
            The article (0 for a text typed that is none) and the breach, or None.
        """
        raw = str(self._option(payload, "article") or "")
        if not raw:
            return None, None
        article, _, breach = raw.partition(":")
        return (int(article) if article.isdigit() else 0), (breach or None)

    def _handle_infractions(self, game: Game | None, user: User, payload: dict) -> str:
        """``/infractions <membre>`` — list a member's infractions (admin-only).

        Mirrors the historical Mee6 ``!infractions`` output; the list is
        truncated to fit Discord's message length limit, newest first.
        """
        if not user.is_admin:
            return MSG_NOT_ADMIN
        target_id = str(self._option(payload, "membre") or "")
        infractions = self.moderation.list_for_user(target_id)
        if not infractions:
            return MSG_NO_INFRACTIONS

        header = f"**Infractions de <@{target_id}>** ({len(infractions)})"
        lines = [header]
        length = len(header)
        # Keep room for the "… et N de plus" note added when the list is cut.
        budget = DISCORD_MESSAGE_MAX_LENGTH - 40
        shown = 0
        for infraction in infractions:
            line = self._format_infraction(infraction)
            if length + 1 + len(line) > budget:
                break
            lines.append(line)
            length += 1 + len(line)
            shown += 1
        if shown < len(infractions):
            lines.append(f"… et {len(infractions) - shown} de plus")
        return "\n".join(lines)

    def _handle_todo(self, game: Game | None, user: User, payload: dict) -> str:
        """``/todo`` — create a task of the admins' todo (admin only).

        Works in any channel; the resolved ``game`` is ignored.

        Args:
            game: Unused (kept for the shared handler signature).
            user: Invoking user (roles refreshed).
            payload: The interaction payload from Discord.

        Returns:
            French reply text for the ephemeral follow-up.
        """
        if not user.is_admin:
            return MSG_NOT_ADMIN
        try:
            draft = TodoDraft(
                title=self._option(payload, "titre"),
                due_on=self._parse_day(self._option(payload, "date_limite")),
            )
            self.todos.create(draft, user.id)
        except _CommandInputError as exc:
            return exc.message
        except ValidationError:
            return MSG_TODO_INVALID
        return MSG_TODO_CREATED

    def _handle_welcome(self, game: Game | None, user: User, payload: dict) -> str:
        """``/accueillir <membre> <tranche>`` — let a new member in, in any channel.

        Also run by the form « Accueillir » opens from a member's message, whose fields are
        named as the options. For the admins and the holders of ``member.welcome``. Nothing is
        posted: the reply says what is done, and leaves the welcome itself to the caller.

        Args:
            game: Unused (kept for the shared handler signature).
            user: Invoking user (roles refreshed).
            payload: The interaction payload from Discord.

        Returns:
            French reply text for the ephemeral follow-up.
        """
        if not user.has_permission(MEMBER_WELCOME):
            return MSG_NOT_A_HOST
        target_id, member, account = self._named_member(payload)
        if member is None:
            return MSG_WELCOME_NOT_HERE
        if account.get("bot"):
            return MSG_WELCOME_BOT
        bracket = self._value(payload, "tranche")
        self._ensure_account(target_id, account)
        try:
            self.ages.welcome(target_id, bracket, user.id)
        except UnauthorizedError:
            return MSG_WELCOME_SELF
        lines = self._welcome_reply(target_id, bracket)
        if not self.rules.has_accepted(target_id, RULES_GENERAL):
            channel_id = SettingsService().get("RULES_CHANNEL_ID")
            channel = f"<#{channel_id}>" if channel_id else "le salon du règlement"
            lines.insert(-1, MSG_WELCOME_RULES_TO_ACCEPT.format(member=target_id, channel=channel))
        return "\n".join(lines)

    @staticmethod
    def _welcome_reply(target_id: str, bracket: str) -> list[str]:
        """What ``/accueillir`` did, and what is left to its caller, line by line."""
        lines = [
            f"<@{target_id}> reçoit le rôle joueur·euse dans quelques secondes. "
            f"Tranche d'âge enregistrée : {AGE_BRACKET_LABELS[bracket]}."
        ]
        if bracket == AGE_BRACKET_MINOR:
            channel_id = SettingsService().get("HELPLINE_CHANNEL_ID")
            lines.append(
                f"Le « téléphone rouge » (<#{channel_id}>) lui est ouvert. Dites-le-lui en "
                "**message privé** : les autres mineur·es lisent ce salon."
                if channel_id
                else MSG_WELCOME_NO_HELPLINE
            )
        lines.append(MSG_WELCOME_NOTHING_POSTED)
        return lines

    def _handle_gm_role(self, game: Game | None, user: User, payload: dict) -> str:
        """``/role-mj [membre]`` — ask for the GM role, or give it to a member, in any channel.

        Args:
            game: Unused (kept for the shared handler signature).
            user: Invoking user (permissions refreshed).
            payload: The interaction payload from Discord.

        Returns:
            French reply text for the ephemeral follow-up, with the GMs' rules once the role
            is given or asked for.
        """
        target_id, member, account = self._named_member(payload)
        if target_id in ("", user.id):
            roles = (payload.get("member") or {}).get("roles") or []
            try:
                given = self.gm_roles.ask(user, roles)
            except UnauthorizedError as exc:
                return MSG_GM_ROLE_REFUSED[exc.code]
            return self._with_gm_rules(MSG_GM_ROLE_GIVEN if given else MSG_GM_ROLE_ASKED)
        if not user.has_permission(GM_ROLE_GRANT):  # before their account is created
            return MSG_GM_ROLE_REFUSED_FOR["GM_ROLE_NOT_GRANTER"]
        if member is None:
            return MSG_GM_ROLE_NOT_HERE
        if account.get("bot"):
            return MSG_GM_ROLE_BOT
        self._ensure_account(target_id, account)
        try:
            self.gm_roles.give(target_id, member.get("roles") or [], user)
        except UnauthorizedError as exc:
            return MSG_GM_ROLE_REFUSED_FOR[exc.code]
        return self._with_gm_rules(
            f"<@{target_id}> reçoit le rôle MJ dans quelques secondes. Rien n'a été posté : "
            "à vous de le lui dire."
        )

    @staticmethod
    def _with_gm_rules(reply: str) -> str:
        """A reply, followed by the link to the GMs' rules when it is set."""
        url = SettingsService().get("GM_RULES_URL")
        return f"{reply}\nLes règles des MJ : {url}" if url else reply

    @staticmethod
    def _parse_day(raw: str | None) -> date | None:
        """Parse a ``JJ/MM/AAAA`` option value, if given.

        Args:
            raw: Raw option string, or None.

        Returns:
            The day, or None.

        Raises:
            _CommandInputError: If the value doesn't match the format.
        """
        try:
            return parse_day(raw)
        except ValueError:
            raise _CommandInputError(MSG_BAD_DAY_FORMAT) from None

    @staticmethod
    def _format_infraction(infraction: Infraction) -> str:
        """Build the one-line French summary of an infraction.

        Args:
            infraction: Infraction to format.

        Returns:
            ``- date — gravité — article — raison — par admin (lien)`` with the
            optional parts omitted when absent.
        """
        parts = [format_local(infraction.created_at, "%d/%m/%Y"), infraction.severity_label]
        cited = ModerationService.cited_article(infraction)
        breach = ModerationService.cited_breach(infraction)
        if cited:
            parts.append(article_name(cited.document, cited.number, cited.article))
        if breach:
            parts.append(breach["label"])
        elif infraction.rule_article:
            parts.append(infraction.rule_article)
        parts.append(infraction.reason)
        if infraction.admin_id:
            parts.append(f"par <@{infraction.admin_id}>")
        line = "- " + " — ".join(parts)
        if infraction.message_link:
            line += f" ({infraction.message_link})"
        return line

    # -------------------------------------------------------------------------
    # Resolution + authorization helpers
    # -------------------------------------------------------------------------

    def _resolve_user(self, payload: dict) -> User:
        """Get-or-create the QuestMaster user from the signed interaction caller.

        Args:
            payload: The interaction payload from Discord.

        Returns:
            The resolved User with roles freshly refreshed.
        """
        member = payload.get("member") or {}
        discord_user = member.get("user") or payload.get("user") or {}
        user, created = self.users.get_or_create(
            user_id=str(discord_user["id"]),
            name=discord_user.get("global_name")
            or discord_user.get("username", USER_PLACEHOLDER_NAME),
            username=discord_user.get("username"),
        )
        if created:
            logger.info(f"User {user.id} created from a Discord interaction")
        self.users.record_activity(user, commit=True)
        user.refresh_roles()
        return user

    def _named_member(self, payload: dict) -> tuple[str, dict | None, dict]:
        """The ``membre`` option (or a sent form's field), with what Discord says of them.

        Args:
            payload: The interaction payload from Discord.

        Returns:
            Their id (empty without the option), themselves as a member of the server with
            their current roles (None: they are not one, a pasted id may be anyone's) and
            their Discord account.
        """
        target_id = str(self._value(payload, "membre") or "")
        resolved = payload["data"].get("resolved") or {}
        member = (resolved.get("members") or {}).get(target_id)
        return target_id, member, (resolved.get("users") or {}).get(target_id) or {}

    def _ensure_account(self, user_id: str, account: dict) -> None:
        """Create a member's QuestMaster account if needed, from their Discord one."""
        self.users.get_or_create(
            user_id,
            name=account.get("global_name") or account.get("username") or USER_PLACEHOLDER_NAME,
            username=account.get("username"),
        )

    def _resolve_target_member(self, payload: dict) -> User:
        """Get-or-create the user targeted by a ``membre`` command option.

        Args:
            payload: The interaction payload from Discord.

        Returns:
            The target User with roles freshly refreshed.
        """
        target_id = str(self._option(payload, "membre") or "")
        target, created = self.users.get_or_create(target_id)
        if created:
            logger.info(f"User {target.id} created from a Discord interaction option")
        target.refresh_roles()
        return target

    def _resolve_game(self, payload: dict) -> Game | None:
        """Resolve the game from the channel the command ran in.

        Args:
            payload: The interaction payload from Discord.

        Returns:
            The matching Game, or None if the channel isn't a game channel.
        """
        channel_id = payload.get("channel_id")
        if not channel_id:
            return None
        return self.games.get_by_channel(channel_id)

    def _is_participant(self, game: Game, user: User) -> bool:
        """Tell whether the user is the GM, an admin, or a registered player.

        Args:
            game: Game the command targets.
            user: Invoking user (roles refreshed).

        Returns:
            True if the user may run participant-level commands.
        """
        return game.gm_id == user.id or user.is_admin or self.games.is_player(game, user.id)

    @staticmethod
    def _is_gm_or_admin(game: Game, user: User) -> bool:
        """Tell whether the user is the game's GM or an admin.

        Args:
            game: Game the command targets.
            user: Invoking user (roles refreshed).

        Returns:
            True if the user may run GM-level commands.
        """
        return game.gm_id == user.id or user.is_admin

    @staticmethod
    def _parse_datetime(raw: str) -> datetime:
        """Parse a ``JJ/MM/AAAA HH:MM`` option value as aware UTC.

        The option value is entered as Europe/Paris wall-clock time (same
        convention as the web form), so it's localized before conversion.

        Args:
            raw: Raw option string.

        Returns:
            The parsed, timezone-aware UTC datetime.

        Raises:
            _CommandInputError: If the value doesn't match the format.
        """
        try:
            naive = datetime.strptime(raw, SLASH_DATE_FORMAT)
        except ValueError:
            raise _CommandInputError(MSG_BAD_DATE_FORMAT)
        return to_utc(naive)

    def _resolve_end(
        self,
        payload: dict,
        start: datetime,
        default_duration: timedelta,
        end_option: str = "fin",
    ) -> datetime:
        """Compute a session end from the ``fin``/``duree`` options.

        Precedence: explicit end datetime, then explicit duration, then
        ``default_duration`` added to ``start``.

        Args:
            payload: The interaction payload from Discord.
            start: Session start the duration is added to.
            default_duration: Fallback when neither option is provided.
            end_option: Name of the end-datetime option (``fin`` or
                ``nouvelle_fin``).

        Returns:
            The resolved session end datetime.

        Raises:
            _CommandInputError: If a provided option value is malformed.
        """
        end_raw = self._option(payload, end_option)
        end = self._parse_datetime(end_raw) if end_raw else None
        try:
            return resolve_session_end(
                start, end, self._option(payload, "duree"), default_duration
            )
        except ValidationError:
            raise _CommandInputError(MSG_BAD_DURATION_FORMAT)

    @staticmethod
    def _find_session(game: Game, start: datetime):
        """Find the game session that starts exactly at ``start``.

        Args:
            game: Game whose sessions are searched.
            start: Session start datetime (as parsed from the command option).

        Returns:
            The matching GameSession, or None.
        """
        return next((s for s in game.sessions if s.start == start), None)

    @classmethod
    def _value(cls, payload: dict, name: str) -> str | None:
        """A slash-command option, or what was picked in the sent form's field of that name.

        Args:
            payload: The interaction payload from Discord.
            name: Option, or field, name.

        Returns:
            The value, or None when neither is there.
        """
        if payload.get("data", {}).get("custom_id"):
            return next(iter(form_values(payload, name)), None)
        return cls._option(payload, name)

    @staticmethod
    def _option(payload: dict, name: str, default=None):
        """Read a slash-command option value from the interaction payload.

        Args:
            payload: The interaction payload from Discord.
            name: Option name to look up.
            default: Value returned when the option is absent.

        Returns:
            The option value, or ``default`` when missing.
        """
        for option in payload.get("data", {}).get("options") or []:
            if option.get("name") == name:
                return option.get("value", default)
        return default

    # -------------------------------------------------------------------------
    # Formatting
    # -------------------------------------------------------------------------

    @staticmethod
    def _game_summary(game: Game) -> str:
        """Build the compact French summary returned by ``/info``.

        Args:
            game: Game to summarize.

        Returns:
            Multi-line summary: name, announcement URL, role (or the player
            list when the game has no dedicated role), next session, status.
        """
        from core.utils.game_embeds import player_mentions

        lines = [
            f"**{game.name}**",
            f"Annonce : {Settings.QUESTMASTER_BASE_URL}/annonces/{game.slug}/",
        ]
        if game.role:
            lines.append(f"Rôle : <@&{game.role}>")
        else:
            mentions = player_mentions(game)
            lines.append(f"Joueur·euses : {mentions}" if mentions else "Joueur·euses : aucun·e")
        upcoming = [s.start for s in game.sessions if s.start >= now_utc()]
        lines.append(
            f"Prochaine session : {format_human(min(upcoming))}"
            if upcoming
            else "Prochaine session : aucune"
        )
        lines.append(f"Statut : {GAME_STATUS_LABELS.get(game.status, game.status)}")
        if game.paused_at:
            until = f" jusqu'au {game.paused_until:%d/%m/%Y}" if game.paused_until else ""
            lines.append(f"Campagne en pause{until}")
        return "\n".join(lines)
