"""Transactional Discord outbox: enqueue Discord actions with the DB change, run them later.

Services never call Discord after ``commit()`` for state-pushing actions. They
enqueue a ``discord_task`` row *before* committing, so the task commits or rolls
back with the change that caused it, and the scheduler's drain job executes it
shortly after, retrying with backoff.

Payloads hold stable identifiers only (game, user, message ids). Executors
resolve a game's *current* role/channel at drain time, and treat a game that
vanished meanwhile, or was archived (its resources deleted), as "nothing left to do".

``setup_game_resources`` (publish, Phase B) is the one multi-step task: it
commits a checkpoint after each Discord step (on the game row, or in the task's
``payload["progress"]``), so a retry resumes where the last attempt stopped.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from config.constants import (
    AGE_BRACKET_MINOR,
    CONTENT_STATUS_PUBLISHED,
    GAME_STATUS_ARCHIVED,
    GRATITUDE_DELIVERED_TEMPLATE,
    HELPLINE_PERMISSION,
    MEMBERSHIP_ROLE_NAME_TEMPLATE,
    MEMBERSHIP_SEASON_END_REMINDER,
    MEMBERSHIP_SEASON_OPEN_TEMPLATE,
    MEMBERSHIP_STATUS_ACTIVE,
    MEMBERSHIP_WELCOME_TEMPLATE,
    PLAYER_ROLE_PERMISSION,
    TODO_LOG_REPLY_FAILED,
    TODO_NOTED_EMOJI,
    TODO_PICTURE_PREVIEW_WIDTH,
    TODO_SOURCE_SYSTEM,
    TODO_TAKEN_EMOJI,
)
from config.settings import Settings
from core.client.picture import download_picture
from core.exceptions import DiscordAPIError, NotFoundError, ValidationError
from core.extensions import cache, db
from core.models import (
    Decision,
    DecisionEdit,
    DiscordTask,
    Game,
    GratitudeCampaign,
    Membership,
    MembershipTier,
    Post,
    Todo,
    TodoLog,
    User,
)
from core.models.discord_task import FAILED_TASKS_ALERT_TASK, SETUP_GAME_RESOURCES_TASK
from core.repositories.base import Pagination
from core.repositories.discord_task import DiscordTaskRepository
from core.repositories.list_filters import DiscordTaskFilters
from core.services.help_discord import SYNC_HELP_FAQ_TASK, sync_help_faq
from core.services.infraction_discord import SYNC_INFRACTION_POST_TASK, sync_infraction_post
from core.services.project_discord import (
    ANNOUNCE_PROJECT_OBJECTION_TASK,
    ANNOUNCE_PROJECT_OUTCOME_TASK,
    ANNOUNCE_PROJECT_STATUS_TASK,
    REMIND_PROJECT_STEP_TASK,
    REMIND_PROJECT_TASK,
    REMOVE_PROJECT_TAG_TASK,
    SYNC_PROJECT_KIND_TASK,
    SYNC_PROJECT_POST_TASK,
    SYNC_PROJECT_VALIDATION_TASK,
    announce_project_objection,
    announce_project_outcome,
    announce_project_status,
    remind_project,
    remind_project_step,
    remove_project_tag,
    sync_project_kind,
    sync_project_post,
    sync_project_validation,
)
from core.services.rules_discord import SYNC_RULES_TASK, sync_rules
from core.services.todo_dependency import is_blocked
from core.utils.decision_message import decision_message, edit_message, result_message
from core.utils.discord_components import build_resume_button_rows
from core.utils.game_embeds import (
    EmbedDetails,
    build_broadcast_content,
    build_pause_embed,
    build_pause_over_embed,
    build_resume_embed,
)
from core.utils.post_message import post_message
from core.utils.timezone import now_utc
from core.utils.todo_message import (
    member_id,
    moderation_post,
    reminder_text,
    reply_failed_text,
    reply_message,
    reply_picture,
    todo_message,
)

if TYPE_CHECKING:
    from core.services.discord import DiscordService

logger = logging.getLogger(__name__)

#: Tasks executed per drain run (the job runs every few seconds).
DRAIN_BATCH_SIZE = 20
#: Attempts before a task is dead-lettered (``failed``).
MAX_ATTEMPTS = 8
#: Times a game's GM may have its failed setup tried again (an admin's retry gives them back).
GM_SETUP_RETRIES = 2
#: How long after a setup failed its GM may have it tried again.
GM_SETUP_RETRY_COOLDOWN = timedelta(minutes=15)
#: Delay before retry N (1-based); the last value repeats.
RETRY_BACKOFF = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=15),
    timedelta(hours=1),
    timedelta(hours=6),
)
#: ``done``/``cancelled`` tasks are kept this long for the admin page.
DEFAULT_RETENTION_DAYS = 7
#: Discord 4xx statuses worth retrying (timeout, rate limit); other 4xx are permanent.
_RETRYABLE_CLIENT_STATUSES = frozenset({408, 429})
#: Game embeds posted in the game's own channel (skipped when it has none).
_CHANNEL_EMBEDS = frozenset(
    {"add-session", "edit-session", "del-session", "register", "session-reminder"}
)
#: Keyword arguments a ``game_embed`` task may carry to ``send_game_embed``.
_EMBED_KWARGS = ("player", "start", "end", "old_start", "old_end")
#: Least time between two alerts about failed tasks (the waiting one counts them all).
FAILED_ALERT_INTERVAL = timedelta(hours=1)
#: Characters of a failed task's error quoted in the admins' alert.
_ALERT_ERROR_LENGTH = 300
#: Saves a resumable task's progress and commits (``None``: commit the game row only).
Checkpoint = Callable[[dict | None], None]


@dataclass(frozen=True)
class SetupRetry:
    """What the GM of a game whose Discord setup failed may still do.

    Attributes:
        remaining: Retries left.
        available_at: When the next one is possible (maybe past).
    """

    remaining: int
    available_at: datetime


# ---------------------------------------------------------------------------
# Executors: (discord_service, payload) -> None. Raise to retry.
# ---------------------------------------------------------------------------


def _load_game(payload: dict) -> Game | None:
    """Reload the task's game, or None (with a log line) if it was deleted or archived.

    Archiving deletes the game's channel, role and announcement (tasks carrying their ids,
    which never load the game) but keeps the ids on the row: whatever else is asked of an
    archived game on Discord (a session's embed, a rename, a new type) has nothing to act on.
    """
    game = db.session.get(Game, payload["game_id"])
    if game is None:
        logger.info(f"Game {payload['game_id']} no longer exists; nothing to do")
    elif game.status == GAME_STATUS_ARCHIVED:
        logger.info(f"Game {game.id} is archived, its Discord resources deleted; nothing to do")
        return None
    return game


def _ignore_missing(action: Callable, *args) -> None:
    """Run a Discord removal, treating "already gone" (404) as success."""
    try:
        action(*args)
    except DiscordAPIError as e:
        if e.status_code != 404:
            raise
        logger.info(f"{getattr(action, '__name__', 'Discord call')}{args}: already gone")


def _grant_game_access(discord: DiscordService, payload: dict) -> None:
    """Give a player access to the game channel: role, or per-member overwrite."""
    game = _load_game(payload)
    if game is None:
        return
    user_id = payload["user_id"]
    if not any(p.id == user_id for p in game.players):
        logger.info(f"User {user_id} left game {game.id} before access was granted")
        return
    if game.role:
        discord.add_role_to_user(user_id, game.role)
        logger.info(f"Role {game.role} added to user {user_id}")
    elif game.channel:
        discord.set_channel_permission(game.channel, user_id, PLAYER_ROLE_PERMISSION)
        logger.info(f"Channel permission granted to user {user_id} on {game.channel}")


def _revoke_game_access(discord: DiscordService, payload: dict) -> None:
    """Remove a player's access to the game channel: role, or per-member overwrite."""
    game = _load_game(payload)
    if game is None:
        return
    user_id = payload["user_id"]
    if any(p.id == user_id for p in game.players):
        logger.info(f"User {user_id} rejoined game {game.id}; keeping their access")
        return
    if game.role:
        _ignore_missing(discord.remove_role_from_user, user_id, game.role)
        logger.info(f"Role {game.role} removed from user {user_id}")
    elif game.channel:
        _ignore_missing(discord.delete_channel_permission, game.channel, user_id)
        logger.info(f"Channel permission removed from user {user_id} on {game.channel}")


def _send_game_embed(discord: DiscordService, payload: dict) -> None:
    """Post (or, for the announcement, edit) a game embed from the game's current state."""
    game = _load_game(payload)
    if game is None:
        return
    embed_type = payload["embed_type"]
    if embed_type == "annonce" and not game.msg_id:
        # Only refreshes an existing announcement; posting it is publish()'s job.
        logger.info(f"Game {game.id} has no announcement to refresh")
        return
    if embed_type in _CHANNEL_EMBEDS and not game.channel:
        logger.warning(f"Game {game.id} has no channel; '{embed_type}' embed skipped")
        return
    kwargs = {key: payload[key] for key in _EMBED_KWARGS if payload.get(key) is not None}
    if kwargs:
        discord.send_game_embed(game, embed_type=embed_type, details=EmbedDetails(**kwargs))
    else:
        discord.send_game_embed(game, embed_type=embed_type)
    logger.info(f"'{embed_type}' embed sent for game {game.id}")


def _announce_game_pause(discord: DiscordService, payload: dict) -> None:
    """Tell a game's channel that the campaign is paused, with the button to resume it.

    A new message replaces the previous one (the return day changed): an edit far up the
    channel would go unseen, and only one button is left.
    """
    game = _load_game(payload)
    if game is None:
        return
    if game.paused_at is None or not game.channel:
        logger.info(f"Game {game.id} is not paused or has no channel; no pause message")
        return
    if game.pause_msg_id:
        _ignore_missing(discord.delete_message, game.pause_msg_id, game.channel)
    message = discord.send_embed(
        build_pause_embed(game), game.channel, components=build_resume_button_rows()
    )
    game.pause_msg_id = message["id"]
    logger.info(f"Pause of game {game.id} announced in channel {game.channel}")


def _send_game_broadcast(discord: DiscordService, payload: dict) -> None:
    """Post an admin's message in a game's channel, unless the game was archived meanwhile."""
    game = _load_game(payload)
    if game is None:
        return
    if not game.channel or game.status not in ("open", "closed"):
        logger.info(f"Game {game.id} is over or has no channel; message not sent")
        return
    content = build_broadcast_content(game, payload["message"], payload["mention_players"])
    discord.send_message(content, game.channel, allowed_mentions={"parse": ["users", "roles"]})
    logger.info(f"Admins' message posted in channel {game.channel} for game {game.id}")


def _close_pause_message(discord: DiscordService, message_id: str, channel_id: str) -> None:
    """Edit a pause's message once it is over, its button gone, unless someone deleted it."""
    try:
        discord.edit_embed(message_id, build_pause_over_embed(), channel_id, components=[])
    except DiscordAPIError as e:
        if e.status_code != 404:
            raise
        logger.info(f"Pause message {message_id}: already gone")


def _announce_game_resume(discord: DiscordService, payload: dict) -> None:
    """Take the button off the pause's message, then tell the channel the campaign resumes."""
    game = _load_game(payload)
    if game is None or not game.channel:
        return
    if payload.get("message_id"):
        _close_pause_message(discord, payload["message_id"], game.channel)
    if game.paused_at is not None:
        logger.info(f"Game {game.id} is paused again; resumption not announced")
        return
    discord.send_embed(build_resume_embed(game), game.channel)
    logger.info(f"Resumption of game {game.id} announced in channel {game.channel}")


def _sync_game_type(discord: DiscordService, payload: dict) -> None:
    """After a type change: move the channel to a matching category, recolor the role."""
    from core.services.channel import ChannelService

    game = _load_game(payload)
    if game is None:
        return
    ChannelService().move_game_channel(discord, game, game.type)
    if game.role:
        discord.update_role_color(game.role, Game.COLORS[game.type])
        logger.info(f"Role {game.role} recolored for type '{game.type}'")


def _role_name(game: Game) -> str:
    """Name of a game's player role."""
    return "PJ_" + game.slug


def _channel_name(game: Game) -> str:
    """Name of a game's channel."""
    return game.slug.lower()


def _rename_game_resources(discord: DiscordService, payload: dict) -> None:
    """After a rename: name the game's role and channel after its slug, fix the pinned link."""
    game = _load_game(payload)
    if game is None:
        return
    if game.role:
        discord.rename_role(game.role, _role_name(game))
        logger.info(f"Role {game.role} renamed for game {game.id}")
    if game.channel:
        # First: Discord allows few channel renames in a row, the link need not wait.
        if not discord.update_game_details(game):
            logger.info(f"Game {game.id} has no pinned details message to update")
        discord.rename_channel(game.channel, _channel_name(game))
        logger.info(f"Channel {game.channel} renamed for game {game.id}")


def _delete_game_channel(discord: DiscordService, payload: dict) -> None:
    """Delete an archived game's channel and free its category slot."""
    from core.services.channel import ChannelService

    ChannelService().release_game_channel(discord, payload["channel_id"])


def _delete_role(discord: DiscordService, payload: dict) -> None:
    """Delete an archived game's role."""
    _ignore_missing(discord.delete_role, payload["role_id"])
    logger.info(f"Role {payload['role_id']} deleted")


def _delete_message(discord: DiscordService, payload: dict) -> None:
    """Delete a Discord message (an archived game's announcement, a recalled todo's)."""
    _ignore_missing(discord.delete_message, payload["message_id"], payload["channel_id"])
    logger.info(f"Message {payload['message_id']} deleted")


#: A season's members role carries no permission: it only marks them.
_MEMBERSHIP_ROLE_PERMISSION = "0"


def _create_membership_role(discord: DiscordService, payload: dict) -> None:
    """Create a tier's « Adhérent·es <season> » role (the drain commits its id with the task)."""
    tier = db.session.get(MembershipTier, payload["tier_id"])
    if tier is None:
        logger.info(f"Membership tier {payload['tier_id']} no longer exists; nothing to do")
        return
    if tier.discord_role_id:
        return
    name = MEMBERSHIP_ROLE_NAME_TEMPLATE.format(season=tier.season)
    tier.discord_role_id = discord.create_role(
        name=name, permissions=_MEMBERSHIP_ROLE_PERMISSION, exact_name=True
    )["id"]
    logger.info(f"Role {tier.discord_role_id} created for membership tier {tier.id}")


def _grant_membership_role(discord: DiscordService, payload: dict) -> None:
    """Give an active member their season's members role.

    Raises:
        LookupError: While the tier's role is not created yet (retried with backoff).
    """
    membership = db.session.get(Membership, payload["membership_id"])
    if membership is None or membership.status != MEMBERSHIP_STATUS_ACTIVE:
        logger.info(f"Membership {payload['membership_id']} is not active; no role to grant")
        return
    if membership.user_id is None:
        return
    role_id = membership.tier.discord_role_id
    if not role_id:
        # Created by its own task (``create_membership_role``), never here: a role
        # created by a try that then fails would be left behind on Discord.
        raise LookupError(f"Membership tier {membership.tier_id} has no Discord role yet")
    discord.add_role_to_user(membership.user_id, role_id)
    logger.info(f"Members role {role_id} added to user {membership.user_id}")


def _welcome_member(discord: DiscordService, payload: dict) -> None:
    """Welcome a new member in the members' channel, mentioning them (them only)."""
    from core.services.setting import SettingsService

    membership = db.session.get(Membership, payload["membership_id"])
    if membership is None or membership.status != MEMBERSHIP_STATUS_ACTIVE:
        logger.info(f"Membership {payload['membership_id']} is not active; no welcome")
        return
    if membership.user_id is None:
        return
    channel_id = SettingsService().get("MEMBERS_CHANNEL_ID")
    if not channel_id:
        logger.warning("No members channel configured; welcome skipped")
        return
    discord.send_message(
        MEMBERSHIP_WELCOME_TEMPLATE.format(
            user=f"<@{membership.user_id}>", season=membership.season
        ),
        channel_id,
        allowed_mentions={"parse": [], "users": [membership.user_id]},
    )
    logger.info(f"Membership {membership.id} welcomed in channel {channel_id}")


def _sync_member_access(discord: DiscordService, payload: dict) -> None:
    """Give a welcomed member the player role; open or close the « téléphone rouge ».

    The channel follows their current age bracket. The same task serves every bracket and
    its log lines never tell which: neither the task list nor the logs give it away.
    """
    from core.services.setting import SettingsService

    user = db.session.get(User, payload["user_id"])
    if user is None:
        logger.info(f"User {payload['user_id']} no longer exists; nothing to do")
        return
    settings = SettingsService()
    if payload["player_role"] and not _give_player_role(discord, user.id, settings):
        return
    channel_id = None
    if user.age_bracket == AGE_BRACKET_MINOR:
        channel_id = settings.get("HELPLINE_CHANNEL_ID") or None
    if user.helpline_channel_id and user.helpline_channel_id != channel_id:
        _ignore_missing(discord.delete_channel_permission, user.helpline_channel_id, user.id)
    if channel_id:
        discord.set_channel_permission(channel_id, user.id, HELPLINE_PERMISSION)
    user.helpline_channel_id = channel_id
    logger.info(f"Discord access of user {user.id} up to date")


def _give_player_role(discord: DiscordService, user_id: str, settings) -> bool:
    """Give a welcomed member the player role.

    Args:
        discord: The Discord service.
        user_id: The member.
        settings: The settings, for the player role.

    Returns:
        False if they left the server meanwhile: nothing more to do for them.

    Raises:
        LookupError: If no player role is configured.
    """
    role_id = settings.get("DISCORD_PLAYER_ROLE_ID")
    if not role_id:
        raise LookupError("No player role is configured")
    try:
        discord.add_role_to_user(user_id, role_id)
    except DiscordAPIError as e:
        if not e.member_gone:
            raise
        logger.info(f"User {user_id} left the server; no access to give")
        return False
    cache.delete(f"user_roles_{user_id}")  # they may log in at once
    return True


#: Task type giving a member the GM role.
GIVE_GM_ROLE_TASK = "give_gm_role"


def _give_gm_role(discord: DiscordService, payload: dict) -> None:
    """Give a member the GM role, unless they left the server or lost the player role meanwhile.

    The roles are read live, not from the cache: a request may wait days for an admin's
    « Donner le rôle », and the GM role always needs the player role (not checked while no player
    role is configured).
    """
    from core.services.setting import SettingsService

    user_id = payload["user_id"]
    settings = SettingsService()
    role_id = settings.get("DISCORD_GM_ROLE_ID")
    if not role_id:
        raise LookupError("No GM role is configured")
    player_role_id = settings.get("DISCORD_PLAYER_ROLE_ID")
    try:
        if player_role_id and player_role_id not in (discord.get_user(user_id).get("roles") or []):
            logger.warning(f"User {user_id} no longer has the player role; no GM role given")
            return
        discord.add_role_to_user(user_id, role_id)
    except DiscordAPIError as e:
        if not e.member_gone:
            raise
        logger.info(f"User {user_id} left the server; no GM role to give")
        return
    cache.delete(f"user_roles_{user_id}")  # they may post a game at once
    logger.info(f"GM role added to user {user_id}")


def _revoke_membership_role(discord: DiscordService, payload: dict) -> None:
    """Take a season's members role back from a membership no longer active."""
    membership = db.session.get(Membership, payload["membership_id"])
    if membership is None or membership.status == MEMBERSHIP_STATUS_ACTIVE:
        logger.info(f"Membership {payload['membership_id']} is active or gone; role kept")
        return
    role_id = membership.tier.discord_role_id
    if membership.user_id is None or not role_id:
        return
    _ignore_missing(discord.remove_role_from_user, membership.user_id, role_id)
    logger.info(f"Members role {role_id} removed from user {membership.user_id}")


def _announce_membership_season(discord: DiscordService, payload: dict) -> None:
    """Announce a season's joining in the members' channel, reminding last season's members."""
    from core.repositories.membership import MembershipTierRepository
    from core.services.setting import SettingsService

    tier = db.session.get(MembershipTier, payload["tier_id"])
    if tier is None or not tier.is_active:
        logger.info(f"Membership tier {payload['tier_id']} is closed or gone; no announcement")
        return
    channel_id = SettingsService().get("MEMBERS_CHANNEL_ID")
    if not channel_id:
        logger.warning("No members channel configured; season announcement skipped")
        return
    previous = MembershipTierRepository().find_with_role(tier.season - 1)
    reminder, roles = "", []
    if previous is not None:
        reminder = MEMBERSHIP_SEASON_END_REMINDER.format(
            role=f"<@&{previous.discord_role_id}>", season=previous.season
        )
        roles = [previous.discord_role_id]
    discord.send_message(
        MEMBERSHIP_SEASON_OPEN_TEMPLATE.format(
            reminder=reminder,
            season=tier.season,
            url=f"{Settings.QUESTMASTER_BASE_URL}/adherer/",
        ),
        channel_id,
        allowed_mentions={"parse": [], "roles": roles},
    )
    logger.info(f"Membership season {tier.season} announced in channel {channel_id}")


def _create_game_role(discord: DiscordService, game: Game) -> None:
    """Create the game's player role (setup step 1)."""
    game.role = discord.create_role(
        name=_role_name(game),
        permissions=PLAYER_ROLE_PERMISSION,
        color=Game.COLORS[game.type],
    )["id"]
    logger.info(f"Role {game.role} created for game {game.id}")


def _create_game_channel(discord: DiscordService, game: Game) -> None:
    """Create the game channel in the smallest category of its type (setup step 2)."""
    from core.services.channel import ChannelService

    channels = ChannelService()
    category = channels.get_category(game.type)
    game.channel = discord.create_channel(
        name=_channel_name(game),
        parent_id=category.id,
        role_id=game.role,
        gm_id=game.gm_id,
    )["id"]
    channels.increment_size(category)
    logger.info(f"Channel {game.channel} created for game {game.id} under {category.id}")


def _pin_game_details(
    discord: DiscordService, game: Game, progress: dict, checkpoint: Checkpoint
) -> None:
    """Post and pin the ``annonce_details`` embed in the channel (setup step 3).

    The game row has no column for this message, so its id is checkpointed in
    the task's progress: a retry after a failed pin pins it instead of reposting.
    """
    if not progress.get("details_msg_id"):
        progress["details_msg_id"] = discord.send_game_embed(game, embed_type="annonce_details")
        checkpoint(progress)
    discord.pin_message(progress["details_msg_id"], game.channel)
    progress["details_pinned"] = True
    checkpoint(progress)
    logger.info(f"Details message pinned in channel {game.channel}")


def _setup_game_resources(discord: DiscordService, payload: dict, checkpoint: Checkpoint) -> None:
    """Publish's Discord side: role, channel, pinned details, then the announcement.

    Each step is skipped when already done (``game.role``/``game.channel``/
    ``game.msg_id`` on the row, the pin in ``payload["progress"]``) and
    checkpointed once done, so a retry resumes exactly where it stopped. The
    role is skipped in direct-permission mode (resolved now: players then get
    per-member overwrites) and whenever the channel already exists. Payload:
    ``game_id``, ``setup`` (create the resources), ``announce`` (post the
    announcement), ``progress`` (checkpoints).
    """
    from core.services.setting import SettingsService

    game = _load_game(payload)
    if game is None:
        return
    if game.status not in ("open", "closed"):
        logger.info(f"Game {game.id} is {game.status}; publish setup skipped")
        return
    if payload.get("setup"):
        if (
            not game.role
            and not game.channel
            and not SettingsService().is_direct_permissions_enabled()
        ):
            _create_game_role(discord, game)
            checkpoint(None)
        if not game.channel:
            _create_game_channel(discord, game)
            checkpoint(None)
        progress = dict(payload.get("progress") or {})
        if not progress.get("details_pinned"):
            _pin_game_details(discord, game, progress, checkpoint)
    if payload.get("announce") and not game.msg_id:
        game.msg_id = discord.send_game_embed(game, embed_type="annonce")
        logger.info(f"Announcement {game.msg_id} posted for game {game.id}")


def _failed_tasks_text(count: int, task: DiscordTask | None) -> str:
    """What the admins are to do of the dead-lettered tasks, quoting the latest."""
    lines = ["La relancer ou l'abandonner." if count == 1 else "Les relancer ou les abandonner."]
    if task is not None and task.status == "failed":
        game = db.session.get(Game, task.game_id) if task.game_id else None
        about = f" (annonce {game.slug})" if game else ""
        error = (task.last_error or "")[:_ALERT_ERROR_LENGTH]
        lines.append(f"Dernière : {task.task_type}{about}\n{error}")
    return "\n".join(lines)


def _alert_failed_tasks(_discord: DiscordService, _payload: dict) -> None:
    """Put the dead-lettered tasks' count, as of now, in the admins' todo.

    One alert waits at a time (see ``_enqueue_failed_alert``): it reports every
    failure since it was queued, quotes the latest one, and says nothing once an
    admin has dealt with them. ``payload["task_id"]`` (the failure that queued
    it) is kept for the admin page only.
    """
    from core.services.todo import TodoService

    repo = DiscordTaskRepository()
    count = repo.count_by_status().get("failed", 0)
    if not count:
        logger.info("No failed Discord task left; alert skipped")
        return
    task = repo.latest_failed(exclude_type=FAILED_TASKS_ALERT_TASK)
    TodoService().add_alert(count, _failed_tasks_text(count, task))
    logger.info(f"Admins alerted about {count} failed Discord task(s)")


#: Announces a gratitude campaign's delivery in the members' channel.
GRATITUDE_DELIVERY_TASK = "announce_gratitude_delivery"


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'s' if count > 1 else ''}"


def _announce_gratitude_delivery(discord: DiscordService, payload: dict) -> None:
    """Tell the members' channel that a campaign's letters are delivered (no mention)."""
    from core.repositories.gratitude import GratitudeLetterRepository
    from core.services.setting import SettingsService

    campaign = db.session.get(GratitudeCampaign, payload["campaign_id"])
    if campaign is None or campaign.delivered_at is None:
        logger.info(f"Gratitude campaign {payload['campaign_id']} not delivered; no announcement")
        return
    channel_id = SettingsService().get("MEMBERS_CHANNEL_ID")
    if not channel_id:
        logger.warning("No members channel configured; gratitude delivery announcement skipped")
        return
    letters, members = GratitudeLetterRepository().delivery_counts(campaign.id)
    if not letters:
        logger.info(f"Gratitude campaign {campaign.id} delivered no letter; no announcement")
        return
    discord.send_message(
        GRATITUDE_DELIVERED_TEMPLATE.format(
            emoji=f"{campaign.emoji} " if campaign.emoji else "",
            name=campaign.name,
            letters=_plural(letters, "lettre"),
            members=_plural(members, "membre"),
            url=f"{Settings.QUESTMASTER_BASE_URL}/profil/?onglet=remerciements",
        ),
        channel_id,
        allowed_mentions={"parse": []},
    )
    logger.info(f"Gratitude campaign {campaign.id} delivery announced in channel {channel_id}")


#: Posts, edits or removes an admin task's message, as the task is when it runs.
SYNC_TODO_MESSAGE_TASK = "sync_todo_message"
#: Posts an admin task's message again, with a mention: an edit notifies nobody.
REMIND_TODO_TASK = "remind_todo"
#: Marks the member's message a task was made from while someone has the task.
MARK_TODO_ORIGIN_TASK = "mark_todo_origin"
#: Answers that message once the task is finished.
REPLY_TODO_TASK = "reply_todo"
#: Copies the pictures of the member's message a system request was made from.
KEEP_TODO_PICTURES_TASK = "keep_todo_pictures"
#: Opens the post of the moderation forum a task asked for, and links it to the task.
OPEN_MODERATION_POST_TASK = "open_moderation_post"
#: Discord refusals meaning the member's message can't be answered: it, or the channel, is
#: gone, or closed to the bot.
_UNREACHABLE = frozenset({400, 403, 404})


def _post_todo(discord: DiscordService, todo: Todo, **reminder) -> None:
    """Post an admin task in the admins' channel (the drain commits its message's id)."""
    from core.services.setting import SettingsService

    channel_id = SettingsService().get("ADMIN_CHANNEL_ID")
    if not channel_id:
        logger.warning(f"No admin channel configured; todo {todo.id} not posted")
        return
    sent = discord.create_message(channel_id, **todo_message(todo), **reminder)
    todo.channel_id, todo.message_id = channel_id, sent["id"]
    logger.info(f"Todo {todo.id} posted as message {todo.message_id}")


def _sync_todo_message(discord: DiscordService, payload: dict) -> None:
    """Bring an admin task's message up to date: posted, edited, or removed once done, taken
    out of the channel or waiting on an open task."""
    todo = db.session.get(Todo, payload["todo_id"])
    if todo is None:
        logger.info(f"Todo {payload['todo_id']} no longer exists; nothing to do")
        return
    if todo.done_at is not None or not todo.in_channel or is_blocked(todo):
        if todo.message_id:
            _ignore_missing(discord.delete_message, todo.message_id, todo.channel_id)
            todo.channel_id = todo.message_id = None
        return
    if todo.message_id:
        try:
            # A change answers the reminder the message may carry: its text goes.
            discord.update_message(
                todo.message_id, todo.channel_id, content="", **todo_message(todo)
            )
            return
        except DiscordAPIError as e:
            if e.status_code != 404:
                raise
            logger.info(f"Message of todo {todo.id} was deleted by hand; posting it again")
    _post_todo(discord, todo)


def _remind_todo(discord: DiscordService, payload: dict) -> None:
    """Recall an admin task: posted again mentioning who took it, the old message removed."""
    from core.services.setting import SettingsService

    todo = db.session.get(Todo, payload["todo_id"])
    if todo is None or todo.done_at is not None or not todo.in_channel or is_blocked(todo):
        logger.info(f"Todo {payload['todo_id']} is done, gone, out of the channel or waiting")
        return
    role_id = SettingsService().get("DISCORD_ADMIN_ROLE_ID")
    mention, allowed = "", {"parse": []}
    if todo.assignee_id:
        mention, allowed = f"<@{todo.assignee_id}> ", {"parse": [], "users": [todo.assignee_id]}
    elif role_id:
        mention, allowed = f"<@&{role_id}> ", {"parse": [], "roles": [role_id]}
    old = {"message_id": todo.message_id, "channel_id": todo.channel_id}
    _post_todo(discord, todo, content=f"{mention}{reminder_text(todo)}", allowed_mentions=allowed)
    if old["message_id"] and old["message_id"] != todo.message_id:
        # Its own task: a failed deletion must not post the reminder twice.
        DiscordOutboxService().enqueue("delete_message", old)


def _mark_todo_origin(discord: DiscordService, payload: dict) -> None:
    """Show on a member's message that it is a task and whether an admin has it, if it can."""
    todo = db.session.get(Todo, payload["todo_id"])
    if todo is None or not todo.origin_message_id:
        return
    message = (todo.origin_message_id, todo.origin_channel_id)
    try:
        discord.set_own_reaction(*message, TODO_NOTED_EMOJI, True)
        discord.set_own_reaction(*message, TODO_TAKEN_EMOJI, todo.assignee_id is not None)
    except DiscordAPIError as e:
        if not _is_permanent(e):
            raise
        logger.info(f"Message of todo {todo.id} could not be marked: {e}")


def _reply_todo(discord: DiscordService, payload: dict) -> None:
    """Answer the member whose request is done; the admin is told when it can't be."""
    from core.services.setting import SettingsService

    todo = db.session.get(Todo, payload["todo_id"])
    if todo is None or not todo.reply:
        logger.info(f"Todo {payload['todo_id']} has no reply to send")
        return
    admin = db.session.get(User, todo.done_by_id) if todo.done_by_id else None
    # Uploaded rather than linked: Discord gives up on some hosts (Tenor answers 404 to the
    # HEAD of a picture it has not cached). The link stays the fallback.
    url = reply_picture(todo)
    picture = download_picture(url) if url else None
    try:
        discord.create_message(
            todo.origin_channel_id,
            reply_to=todo.origin_message_id,
            allowed_mentions={"parse": [], "replied_user": True},
            picture=picture,
            **reply_message(todo, admin, picture.name if picture else None),
        )
        return
    except DiscordAPIError as e:
        if e.status_code not in _UNREACHABLE:
            raise
        logger.warning(f"Reply of todo {todo.id} refused: {e}")
    todo.logs.append(TodoLog(action=TODO_LOG_REPLY_FAILED))
    channel_id = SettingsService().get("ADMIN_CHANNEL_ID")
    if channel_id:
        mentions = {"parse": [], "users": [todo.done_by_id] if todo.done_by_id else []}
        discord.create_message(
            channel_id, content=reply_failed_text(todo), allowed_mentions=mentions
        )


def _keep_todo_pictures(_discord: DiscordService, payload: dict) -> None:
    """Copy the pictures of a task's message before their addresses expire."""
    from core.services.media import MediaService

    todo = db.session.get(Todo, payload["todo_id"])
    if todo is None:
        return
    for picture in [each for each in todo.pictures if each.preview is None]:
        found = download_picture(picture.url)
        try:
            if found is None:
                raise ValidationError("Not downloaded.", field="file")
            picture.preview = MediaService().thumbnail(found.content, TODO_PICTURE_PREVIEW_WIDTH)
            picture.content = found.content
        except ValidationError as e:
            logger.warning(f"Picture {picture.id} of todo {todo.id} left out: {e}")
            todo.pictures.remove(picture)


def _open_moderation_post(discord: DiscordService, payload: dict) -> None:
    """Open a task's post in the moderation forum; its link goes on the task."""
    from core.services.setting import SettingsService
    from core.services.todo import discord_link

    todo = db.session.get(Todo, payload["todo_id"])
    if todo is None or any(link["kind"] == "moderation" for link in todo.links):
        logger.info(f"Todo {payload['todo_id']} is gone or has its post; nothing to do")
        return
    settings = SettingsService()
    forum_id = settings.get("MODERATION_FORUM_ID")
    if not forum_id:
        logger.warning(f"No moderation forum configured; post of todo {todo.id} not opened")
        return
    member = member_id(todo)
    user = db.session.get(User, member) if member else None
    name = (user.name if user else None) or todo.origin_author
    prefix = settings.get("MODERATION_POST_PREFIX") or ""
    opening = moderation_post(todo, prefix, name)
    post = discord.create_forum_post(forum_id, opening["name"], opening["message"])
    todo.links = [*todo.links, *discord_link("moderation", post["id"])]
    DiscordOutboxService().enqueue(SYNC_TODO_MESSAGE_TASK, {"todo_id": todo.id})
    logger.info(f"Todo {todo.id}: moderation post {post['id']} opened")


#: Posts or edits a decision's message, as the decision is when it runs.
SYNC_DECISION_TASK = "sync_decision_message"
#: Answers that message with the result.
ANNOUNCE_DECISION_TASK = "announce_decision"
#: Answers it with an edit that cleared its votes or changed its outcome.
ANNOUNCE_DECISION_EDIT_TASK = "announce_decision_edit"


def _post_decision(discord: DiscordService, decision: Decision) -> None:
    """Post an open decision, mentioning the admins (the drain commits its message's id)."""
    from core.services.setting import SettingsService

    settings = SettingsService()
    channel_id = settings.get("DECISIONS_CHANNEL_ID")
    if decision.outcome is not None or not channel_id:
        logger.info(f"Decision {decision.id} is over or has no channel; not posted")
        return
    role_id = settings.get("DISCORD_ADMIN_ROLE_ID")
    sent = discord.create_message(
        channel_id,
        content=f"<@&{role_id}> Une décision à prendre." if role_id else None,
        allowed_mentions={"parse": [], "roles": [role_id] if role_id else []},
        **decision_message(decision),
    )
    decision.channel_id, decision.message_id = channel_id, sent["id"]
    logger.info(f"Decision {decision.id} posted as message {decision.message_id}")


def _sync_decision_message(discord: DiscordService, payload: dict) -> None:
    """Bring a decision's message up to date: posted, or edited."""
    decision = db.session.get(Decision, payload["decision_id"])
    if decision is None:
        return
    if decision.message_id:
        try:
            discord.update_message(
                decision.message_id, decision.channel_id, **decision_message(decision)
            )
            return
        except DiscordAPIError as e:
            if e.status_code != 404:
                raise
            logger.info(f"Message of decision {decision.id} was deleted by hand")
    _post_decision(discord, decision)


def _reply_to_decision(discord: DiscordService, decision: Decision, message: dict) -> None:
    """Answer a decision's message; posted alone if it was deleted."""
    from core.services.setting import SettingsService

    channel_id = decision.channel_id or SettingsService().get("DECISIONS_CHANNEL_ID")
    if not channel_id:
        logger.warning(f"No decisions' channel; answer to decision {decision.id} not posted")
        return
    if decision.message_id:
        try:
            discord.create_message(channel_id, reply_to=decision.message_id, **message)
            return
        except DiscordAPIError as e:
            if e.status_code != 400:  # Discord's answer when the message is deleted
                raise
            logger.info(f"Message of decision {decision.id} can't be answered: {e}")
    discord.create_message(channel_id, **message)


def _announce_decision(discord: DiscordService, payload: dict) -> None:
    """Answer a closed decision's message with its result."""
    decision = db.session.get(Decision, payload["decision_id"])
    if decision is None or decision.outcome is None:
        return
    _reply_to_decision(
        discord, decision, {"allowed_mentions": {"parse": []}, **result_message(decision)}
    )


def _announce_decision_edit(discord: DiscordService, payload: dict) -> None:
    """Answer a decision's message with an edit: votes cleared (the admins mentioned), or a
    changed outcome."""
    from core.services.setting import SettingsService

    edit = db.session.get(DecisionEdit, payload["edit_id"])
    decision = db.session.get(Decision, edit.decision_id) if edit else None
    if decision is None:
        return
    role_id = SettingsService().get("DISCORD_ADMIN_ROLE_ID") if edit.reset_votes else None
    message = {
        "content": f"<@&{role_id}> Une décision a changé : votez à nouveau." if role_id else None,
        "allowed_mentions": {"parse": [], "roles": [role_id] if role_id else []},
        **edit_message(decision, edit),
    }
    _reply_to_decision(discord, decision, message)


#: Announces an article of the public site.
ANNOUNCE_POST_TASK = "announce_post"


def _announce_post(discord: DiscordService, payload: dict) -> None:
    """Announce an article, unless it was deleted or taken offline since."""
    from core.services.setting import SettingsService

    post = db.session.get(Post, payload["post_id"])
    if post is None or post.status != CONTENT_STATUS_PUBLISHED:
        return
    channel_id = post.announce_channel_id or SettingsService().get("NEWS_CHANNEL_ID")
    if not channel_id:
        logger.warning(f"No channel to announce post {post.id} in")
        return
    discord.create_message(channel_id, allowed_mentions={"parse": []}, **post_message(post))
    logger.info(f"Post {post.id} announced in channel {channel_id}")


#: Executors: ``(discord, payload)``, plus a ``checkpoint`` for the resumable ones.
TASK_REGISTRY: dict[str, Callable[..., None]] = {
    "grant_game_access": _grant_game_access,
    "revoke_game_access": _revoke_game_access,
    "game_embed": _send_game_embed,
    "game_broadcast": _send_game_broadcast,
    "announce_game_pause": _announce_game_pause,
    "announce_game_resume": _announce_game_resume,
    "sync_game_type": _sync_game_type,
    "rename_game_resources": _rename_game_resources,
    "delete_game_channel": _delete_game_channel,
    "delete_role": _delete_role,
    "delete_message": _delete_message,
    "create_membership_role": _create_membership_role,
    "grant_membership_role": _grant_membership_role,
    "welcome_member": _welcome_member,
    "sync_member_access": _sync_member_access,
    GIVE_GM_ROLE_TASK: _give_gm_role,
    "revoke_membership_role": _revoke_membership_role,
    "announce_membership_season": _announce_membership_season,
    GRATITUDE_DELIVERY_TASK: _announce_gratitude_delivery,
    SYNC_TODO_MESSAGE_TASK: _sync_todo_message,
    REMIND_TODO_TASK: _remind_todo,
    MARK_TODO_ORIGIN_TASK: _mark_todo_origin,
    REPLY_TODO_TASK: _reply_todo,
    KEEP_TODO_PICTURES_TASK: _keep_todo_pictures,
    OPEN_MODERATION_POST_TASK: _open_moderation_post,
    SYNC_DECISION_TASK: _sync_decision_message,
    ANNOUNCE_DECISION_TASK: _announce_decision,
    ANNOUNCE_DECISION_EDIT_TASK: _announce_decision_edit,
    ANNOUNCE_POST_TASK: _announce_post,
    SYNC_HELP_FAQ_TASK: sync_help_faq,
    SYNC_PROJECT_POST_TASK: sync_project_post,
    ANNOUNCE_PROJECT_STATUS_TASK: announce_project_status,
    SYNC_PROJECT_KIND_TASK: sync_project_kind,
    REMOVE_PROJECT_TAG_TASK: remove_project_tag,
    REMIND_PROJECT_TASK: remind_project,
    REMIND_PROJECT_STEP_TASK: remind_project_step,
    SYNC_PROJECT_VALIDATION_TASK: sync_project_validation,
    ANNOUNCE_PROJECT_OBJECTION_TASK: announce_project_objection,
    ANNOUNCE_PROJECT_OUTCOME_TASK: announce_project_outcome,
    SYNC_RULES_TASK: sync_rules,
    SYNC_INFRACTION_POST_TASK: sync_infraction_post,
    SETUP_GAME_RESOURCES_TASK: _setup_game_resources,
    FAILED_TASKS_ALERT_TASK: _alert_failed_tasks,
}
#: Task types whose executor also takes a ``checkpoint`` (multi-step, resumable).
_RESUMABLE_TASKS = frozenset({SETUP_GAME_RESOURCES_TASK, SYNC_HELP_FAQ_TASK, SYNC_RULES_TASK})


def _is_permanent(exc: Exception) -> bool:
    """Whether retrying cannot help (Discord rejected the request itself)."""
    return (
        isinstance(exc, DiscordAPIError)
        and 400 <= exc.status_code < 500
        and exc.status_code not in _RETRYABLE_CLIENT_STATUSES
    )


def _backoff(attempts: int) -> timedelta:
    """Delay before the next try, after ``attempts`` failed ones."""
    return RETRY_BACKOFF[min(attempts, len(RETRY_BACKOFF)) - 1]


class DiscordOutboxService:
    """Enqueue Discord actions inside the caller's transaction; drain them later.

    ``enqueue*`` methods only add and flush — never commit — so the task rides
    the calling service's transaction. ``drain`` (scheduler) and the admin
    operations own their own commits.
    """

    def __init__(self, repository=None, discord_service=None):
        self.repo = repository or DiscordTaskRepository()
        self._discord = discord_service

    @property
    def discord(self) -> DiscordService:
        """DiscordService used by the executors (created on first drain)."""
        if self._discord is None:
            from core.services.discord import DiscordService

            self._discord = DiscordService()
        return self._discord

    # -- Enqueue (no commit) --------------------------------------------------

    def enqueue(self, task_type: str, payload: dict, game_id: int | None = None) -> DiscordTask:
        """Add a task to the current transaction (flushed, not committed).

        Args:
            task_type: Key of ``TASK_REGISTRY``.
            payload: JSON-serializable executor arguments (stable ids only).
            game_id: Game the task belongs to, for per-game ordering.

        Returns:
            The pending DiscordTask.

        Raises:
            ValueError: If ``task_type`` has no executor.
        """
        if task_type not in TASK_REGISTRY:
            raise ValueError(f"Unknown Discord task type: {task_type}")
        return self.repo.add(DiscordTask(task_type=task_type, payload=payload, game_id=game_id))

    def enqueue_game_embed(self, game: Game, embed_type: str, **kwargs: str) -> DiscordTask:
        """Enqueue a game embed, rendered from the game's state at drain time.

        Args:
            game: Game the embed is about.
            embed_type: ``send_game_embed`` type (``annonce`` refreshes the announcement).
            **kwargs: ``player``, ``start``, ``end``, ``old_start``, ``old_end`` (strings).

        Returns:
            The pending DiscordTask.

        Raises:
            ValueError: If an unsupported keyword argument is given.
        """
        unknown = set(kwargs) - set(_EMBED_KWARGS)
        if unknown:
            raise ValueError(f"Unsupported embed arguments: {sorted(unknown)}")
        payload = {"game_id": game.id, "embed_type": embed_type, **kwargs}
        return self.enqueue("game_embed", payload, game_id=game.id)

    def enqueue_grant_access(self, game: Game, user_id: str) -> DiscordTask:
        """Enqueue granting a player access to the game channel.

        Args:
            game: Game the player joined.
            user_id: Discord ID of the player.

        Returns:
            The pending DiscordTask.
        """
        payload = {"game_id": game.id, "user_id": user_id}
        return self.enqueue("grant_game_access", payload, game_id=game.id)

    def enqueue_revoke_access(self, game: Game, user_id: str) -> DiscordTask:
        """Enqueue removing a player's access to the game channel.

        Args:
            game: Game the player left.
            user_id: Discord ID of the player.

        Returns:
            The pending DiscordTask.
        """
        payload = {"game_id": game.id, "user_id": user_id}
        return self.enqueue("revoke_game_access", payload, game_id=game.id)

    def enqueue_member_access(self, user_id: str, *, player_role: bool) -> DiscordTask:
        """Enqueue the update of what a member may see on Discord, after their age bracket.

        Args:
            user_id: The member.
            player_role: Also give them the player role (their welcome).

        Returns:
            The pending task.
        """
        return self.enqueue("sync_member_access", {"user_id": user_id, "player_role": player_role})

    def enqueue_game_setup(self, game: Game, *, setup: bool, announce: bool) -> DiscordTask:
        """Enqueue a publish's Discord work as one resumable task.

        Args:
            game: Game being published.
            setup: Create the role, channel and pinned details message.
            announce: Post the announcement (its id is written to ``game.msg_id``).

        Returns:
            The pending DiscordTask.
        """
        payload = {"game_id": game.id, "setup": setup, "announce": announce, "progress": {}}
        return self.enqueue(SETUP_GAME_RESOURCES_TASK, payload, game_id=game.id)

    def setup_status(self, game_id: int) -> str | None:
        """Status of a game's latest publish setup task.

        Args:
            game_id: Game primary key.

        Returns:
            ``pending``, ``done``, ``failed`` or ``cancelled``; None if it never had one.
        """
        task = self.repo.latest_for_game(game_id, SETUP_GAME_RESOURCES_TASK)
        return task.status if task else None

    def announcement_queued(self, game_id: int) -> bool:
        """Whether a game's announcement is accepted but not posted yet.

        Args:
            game_id: Game primary key.

        Returns:
            True if the latest publish setup task posts the announcement and is
            pending, or failed and awaiting a retry.
        """
        task = self.repo.latest_for_game(game_id, SETUP_GAME_RESOURCES_TASK)
        return (
            task is not None
            and task.status in ("pending", "failed")
            and bool(task.payload.get("announce"))
        )

    @staticmethod
    def _setup_retry(task: DiscordTask) -> SetupRetry:
        return SetupRetry(
            remaining=max(0, GM_SETUP_RETRIES - task.payload.get("gm_retries", 0)),
            available_at=(task.completed_at or now_utc()) + GM_SETUP_RETRY_COOLDOWN,
        )

    def setup_retry(self, game_id: int) -> SetupRetry | None:
        """What a GM may do about a game's failed setup.

        Args:
            game_id: Game primary key.

        Returns:
            The retries left, or None when the latest setup did not fail.
        """
        task = self.repo.latest_for_game(game_id, SETUP_GAME_RESOURCES_TASK)
        return self._setup_retry(task) if task and task.status == "failed" else None

    def requeue_failed_setup(self, game_id: int) -> DiscordTask:
        """Put a game's failed setup back in the queue for one attempt (the caller commits).

        It resumes from its checkpoint; a new failure is final at once.

        Args:
            game_id: Game primary key.

        Returns:
            The pending task, its row locked.

        Raises:
            ValidationError: Code ``SETUP_NOT_FAILED``, ``SETUP_RETRIES_EXHAUSTED`` or
                ``SETUP_RETRY_TOO_SOON`` (``details.retry_after``, seconds).
        """
        task = self.repo.latest_for_game(game_id, SETUP_GAME_RESOURCES_TASK)
        # Only a failed task is locked: the drain holds a pending one while it calls Discord.
        if task is not None and task.status == "failed":
            db.session.refresh(task, with_for_update=True)
        if task is None or task.status != "failed":
            raise ValidationError("The Discord setup did not fail.", code="SETUP_NOT_FAILED")
        allowed = self._setup_retry(task)
        if not allowed.remaining:
            raise ValidationError(
                "No retry left: an admin must look into it.", code="SETUP_RETRIES_EXHAUSTED"
            )
        wait = (allowed.available_at - now_utc()).total_seconds()
        if wait > 0:
            raise ValidationError(
                "The Discord setup failed too recently to be retried.",
                code="SETUP_RETRY_TOO_SOON",
                details={"retry_after": int(wait) + 1},
            )
        task.payload = {**task.payload, "gm_retries": task.payload.get("gm_retries", 0) + 1}
        task.status = "pending"
        task.attempts = MAX_ATTEMPTS - 1
        task.next_attempt_at = now_utc()
        task.completed_at = None
        return task

    # -- Drain (scheduler) ----------------------------------------------------

    def drain(self, batch_size: int = DRAIN_BATCH_SIZE) -> int:
        """Execute due tasks one by one, each in its own transaction.

        Args:
            batch_size: Maximum number of tasks executed in this run.

        Returns:
            Number of tasks executed (successfully or not).
        """
        processed = 0
        while processed < batch_size:
            task = self.repo.claim_next_due(now_utc())
            if task is None:
                db.session.rollback()  # end the read transaction
                break
            self._execute(task)
            processed += 1
        return processed

    def _execute(self, task: DiscordTask) -> None:
        """Run one claimed task and record the outcome (commits).

        Args:
            task: Locked pending task.
        """
        task_id, task_type, payload = task.id, task.task_type, dict(task.payload)
        try:
            executor = TASK_REGISTRY[task_type]  # unknown after an image rollback: a failure too
            if task_type in _RESUMABLE_TASKS:
                executor(
                    self.discord, payload, lambda progress: self._checkpoint(task_id, progress)
                )
            else:
                executor(self.discord, payload)
        except Exception as exc:  # any failure (bug included) is recorded on the task, never lost
            db.session.rollback()  # drop the executor's partial DB work
            task = self.repo.get_by_id(task_id)
            self._record_failure(task, exc)
        else:
            task.status = "done"
            task.attempts += 1
            task.last_error = None
            task.completed_at = now_utc()
        db.session.commit()

    def _checkpoint(self, task_id: int, progress: dict | None) -> None:
        """Commit a resumable task's work so far, then re-lock its row.

        Args:
            task_id: Task being executed.
            progress: New ``payload["progress"]``, or None to keep it.
        """
        if progress is not None:
            task = self.repo.get_by_id(task_id)
            task.payload = {**task.payload, "progress": dict(progress)}
        db.session.commit()
        self.repo.lock(task_id)  # the commit released the claim's row lock

    def _record_failure(self, task: DiscordTask, exc: Exception) -> None:
        """Schedule a retry with backoff, or dead-letter the task.

        Args:
            task: Task whose execution just failed.
            exc: The failure.
        """
        task.attempts += 1
        task.last_error = f"{type(exc).__name__}: {exc}"[:2000]
        if _is_permanent(exc) or task.attempts >= MAX_ATTEMPTS:
            task.status = "failed"
            task.completed_at = now_utc()
            logger.error(
                f"Discord task {task.id} ({task.task_type}, game {task.game_id}) failed "
                f"permanently after {task.attempts} attempt(s): {task.last_error}"
            )
            self._enqueue_failed_alert(task)
            return
        task.next_attempt_at = now_utc() + _backoff(task.attempts)
        logger.warning(
            f"Discord task {task.id} ({task.task_type}, game {task.game_id}) failed, "
            f"retry {task.attempts}/{MAX_ATTEMPTS - 1} at {task.next_attempt_at}: "
            f"{task.last_error}",
            exc_info=not isinstance(exc, DiscordAPIError),
        )

    @staticmethod
    def _posts_the_alert(task: DiscordTask) -> bool:
        """Whether a task is the message of the admins' todo about failed tasks."""
        if task.task_type not in (SYNC_TODO_MESSAGE_TASK, REMIND_TODO_TASK):
            return False
        todo = db.session.get(Todo, task.payload["todo_id"])
        return todo is not None and todo.source == TODO_SOURCE_SYSTEM

    def _enqueue_failed_alert(self, task: DiscordTask) -> None:
        """Queue the admins' alert about a dead letter, in its transaction (no commit).

        Skipped when an alert is already waiting (it will count this one too), and
        for a failed alert or its own message, so a broken admin channel cannot loop. A new
        alert waits until ``FAILED_ALERT_INTERVAL`` after the last one: a burst
        of failures makes one message an hour at most.

        Args:
            task: Task just dead-lettered.
        """
        if task.task_type == FAILED_TASKS_ALERT_TASK or self._posts_the_alert(task):
            return
        if self.repo.has_pending(FAILED_TASKS_ALERT_TASK):
            return
        alert = self.enqueue(FAILED_TASKS_ALERT_TASK, {"task_id": task.id})
        last = self.repo.last_done_at(FAILED_TASKS_ALERT_TASK)
        if last is not None:
            alert.next_attempt_at = max(now_utc(), last + FAILED_ALERT_INTERVAL)

    # -- Retention + admin ----------------------------------------------------

    def prune(self, retention_days: int = DEFAULT_RETENTION_DAYS) -> int:
        """Delete ``done``/``cancelled`` tasks older than the retention window and commit.

        Args:
            retention_days: Finished tasks older than this many days are deleted.

        Returns:
            Number of deleted rows.
        """
        deleted = self.repo.prune_finished(now_utc() - timedelta(days=retention_days))
        db.session.commit()
        return deleted

    def list_paginated(
        self, page: int = 1, per_page: int = 25, filters: DiscordTaskFilters = DiscordTaskFilters()
    ) -> Pagination:
        """Get a page of tasks, newest first.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            filters: Status, creation period and attempts (see :class:`DiscordTaskFilters`).

        Returns:
            Pagination of DiscordTask instances.
        """
        return self.repo.paginate_filtered(page=page, per_page=per_page, filters=filters)

    def count_by_status(self) -> dict[str, int]:
        """Count tasks per status.

        Returns:
            Mapping of status to number of tasks.
        """
        return self.repo.count_by_status()

    def _get(self, task_id: int) -> DiscordTask:
        task = self.repo.get_by_id(task_id)
        if task is None:
            raise NotFoundError(
                "Discord task not found", resource_type="DiscordTask", resource_id=task_id
            )
        return task

    def retry(self, task_id: int) -> DiscordTask:
        """Put a task back in the queue to run as soon as possible, attempts reset.

        A game setup's GM gets their retries back.

        Args:
            task_id: Task primary key.

        Returns:
            The pending task.

        Raises:
            NotFoundError: If the task does not exist.
            ValidationError: If the task already succeeded.
        """
        task = self._get(task_id)
        if task.status == "done":
            raise ValidationError("A completed task cannot be retried.", field="status")
        task.payload = {key: value for key, value in task.payload.items() if key != "gm_retries"}
        task.status = "pending"
        task.attempts = 0
        task.next_attempt_at = now_utc()
        task.completed_at = None
        db.session.commit()
        logger.info(f"Discord task {task.id} ({task.task_type}) requeued")
        return task

    def cancel(self, task_id: int) -> DiscordTask:
        """Give up on a pending or dead-lettered task.

        Args:
            task_id: Task primary key.

        Returns:
            The cancelled task.

        Raises:
            NotFoundError: If the task does not exist.
            ValidationError: If the task is already done or cancelled.
        """
        task = self._get(task_id)
        if task.status not in ("pending", "failed"):
            raise ValidationError("Only pending or failed tasks can be cancelled.", field="status")
        task.status = "cancelled"
        task.completed_at = now_utc()
        db.session.commit()
        logger.info(f"Discord task {task.id} ({task.task_type}) cancelled")
        return task
