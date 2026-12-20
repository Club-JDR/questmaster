"""Game service for business logic."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Optional
from urllib.parse import urlparse

from slugify import slugify
from sqlalchemy.exc import SQLAlchemyError

from config.constants import (
    ALERT_MESSAGE_MAX_LENGTH,
    ALERT_REASONS,
    BADGE_CAMPAIGN_GM_ID,
    BADGE_CAMPAIGN_ID,
    BADGE_OS_GM_ID,
    BADGE_OS_ID,
    DISCORD_MESSAGE_MAX_LENGTH,
    EVENT_ACTION_ALERT,
    EVENT_ACTION_ARCHIVE,
    EVENT_ACTION_CREATE,
    EVENT_ACTION_EDIT,
    EVENT_ACTION_REGISTER,
    EVENT_ACTION_UNREGISTER,
    MAX_SLUG_LENGTH,
    RULES_GENERAL,
    RULES_GM,
)
from core.exceptions import (
    DuplicateRegistrationError,
    GameClosedError,
    GameFullError,
    GameNotBranchableError,
    GamePostingBlockedError,
    NotFoundError,
    PastDateError,
    QuestMasterError,
    ScheduleConflictError,
    SessionConflictError,
    TrophiesAlreadyAwardedError,
    TrophiesNotAwardedError,
    TrophyAwardFailedError,
    ValidationError,
)
from core.extensions import db
from core.models import Game, GameViewer, User
from core.repositories.base import Pagination
from core.repositories.game import GameRepository
from core.repositories.game_viewer import GameViewerRepository
from core.services.game_pause import GamePauseService
from core.services.game_session import GameSessionService, SessionChange
from core.services.player_preferences import PlayerPreferenceService
from core.services.rate_limit import (
    ALERT_LIMIT,
    NOTIFY_LIMIT,
    SETUP_RETRY_LIMIT,
    RateLimitService,
)
from core.services.rules import RulesService
from core.services.todo import TodoReport, TodoService, discord_link, report_title
from core.services.trophy import TrophyService
from core.services.user import UserService
from core.utils.logger import log_game_event
from core.utils.scheduling import intervals_overlap
from core.utils.timezone import format_human, now_utc, parse_wall_clock_datetime

if TYPE_CHECKING:
    from core.services.discord_outbox import SetupRetry

logger = logging.getLogger(__name__)

# GM/player trophy pair awarded (and revoked) per game type; game types with
# no entry here (e.g. special events) have no configured trophy.
_TROPHY_MAP_BY_GAME_TYPE = {
    "oneshot": (BADGE_OS_GM_ID, BADGE_OS_ID),
    "campaign": (BADGE_CAMPAIGN_GM_ID, BADGE_CAMPAIGN_ID),
}


@dataclass(frozen=True)
class AlertDetails:
    """What a report from the game page is about, beyond its message (all optional).

    Attributes:
        reason: Key of ``ALERT_REASONS`` (the template the reporter started from).
        target_id: The person concerned: the game's GM or one of its players.
        session_id: The session concerned, one of the game's.
    """

    reason: str | None = None
    target_id: str | None = None
    session_id: int | None = None


def _role_in_game(game: Game, user_id: str) -> str:
    if user_id == game.gm_id:
        return "MJ"
    if any(player.id == user_id for player in game.players):
        return "Joueur·euse"
    return "Admin"


class GameService:
    """Service layer for Game business logic.

    Handles game creation, updates, status transitions, player registration,
    and Discord integration. Owns transaction boundaries (commits).
    """

    def __init__(
        self,
        repository=None,
        user_service=None,
        session_service=None,
        trophy_service=None,
        discord_service=None,
        settings_service=None,
        viewer_repository=None,
        outbox=None,
    ):
        from core.services.discord import DiscordService
        from core.services.discord_outbox import DiscordOutboxService
        from core.services.setting import SettingsService

        self.repo = repository or GameRepository()
        self.user_service = user_service or UserService()
        self.session_service = session_service or GameSessionService()
        self.trophy_service = trophy_service or TrophyService()
        self.discord = discord_service or DiscordService()
        self.settings_service = settings_service or SettingsService()
        self.rate_limits = RateLimitService()
        self.player_preferences = PlayerPreferenceService()
        self.viewer_repo = viewer_repository or GameViewerRepository()
        # State-pushing Discord calls go through the outbox (enqueued before
        # commit, executed by the scheduler), publish() included; only reads
        # and the user-composed messages still call Discord inline.
        self.outbox = outbox or DiscordOutboxService(discord_service=self.discord)
        self.todos = TodoService(outbox=self.outbox)
        self.rules = RulesService(outbox=self.outbox)

    def list_all(self) -> list[Game]:
        """List all games ordered by date (most recent first).

        Intended for the admin panel.

        Returns:
            List of Game instances.
        """
        return self.repo.get_all_ordered()

    def get_open_preview(self, user_payload: dict) -> dict:
        """Return the dashboard's "Annonces ouvertes" preview.

        Previews the latest open announcements, capped at the admin-configurable
        ``dashboard_open_limit`` setting. ``open_hidden`` is how many further open
        games exist beyond the preview (drives the "Voir tout" link).

        Args:
            user_payload: Auth payload (used only for draft visibility rules; the
                open-status query never exposes drafts). May be anonymous.

        Returns:
            Dict with ``open_games`` (a list of Game models) and ``open_hidden``
            (int count of open games beyond the preview).
        """
        open_limit = self.settings_service.get_dashboard_open_limit()
        result = self.repo.search(
            {"status": ["open"]}, page=1, per_page=open_limit, user_payload=user_payload
        )
        return {
            "open_games": result.items,
            "open_hidden": max(result.total - len(result.items), 0),
        }

    def _lock_by_slug(self, slug: str) -> Game:
        """Get a game by slug, its row locked until the commit and its state current.

        Args:
            slug: Game slug.

        Returns:
            The locked game.

        Raises:
            NotFoundError: If the game doesn't exist.
        """
        game = self.repo.get_for_update(self.get_by_slug(slug).id)
        if game is None:
            raise NotFoundError("Game not found", resource_type="Game", resource_id=slug)
        return game

    @staticmethod
    def _invalidate_dashboard_stats(*user_ids: str) -> None:
        """Drop cached dashboard stats for the given users (ignoring falsy IDs).

        The club-wide statistics are dropped too: every caller changes a game's
        roster or lifecycle, which the ``/stats/`` figures aggregate.
        """
        from core.services.stats import StatsService

        stats_service = StatsService()
        for user_id in user_ids:
            if user_id:
                stats_service.invalidate(user_id)
        StatsService.invalidate_club()

    def list_paginated(
        self, page: int = 1, per_page: int = 25, filters: dict | None = None
    ) -> Pagination:
        """List games (all statuses) paginated and filtered, for the admin panel.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            filters: Text, statuses, badges awarded, type, public, system, VTT,
                GM name, days without a session and days paused (see ``GameRepository.paginate_admin``).

        Returns:
            Pagination result of Game instances ordered by date (newest first).
        """
        return self.repo.paginate_admin(page=page, per_page=per_page, filters=filters)

    def list_by_gm(self, gm_id: str) -> list[Game]:
        """List all games run by a given GM.

        Args:
            gm_id: GM user ID.

        Returns:
            List of Game instances GMed by this user.
        """
        return self.repo.find_by_gm(gm_id)

    def list_by_player(self, player_id: str) -> list[Game]:
        """List all games a given user is registered to as a player.

        Args:
            player_id: Player user ID.

        Returns:
            List of Game instances where the user is a registered player.
        """
        return self.repo.find_by_player(player_id)

    def list_by_viewer(self, user_id: str) -> list[Game]:
        """List all games a given user follows as a viewer (spectator).

        Args:
            user_id: Viewer's user ID.

        Returns:
            List of Game instances this user follows as a spectator.
        """
        return self.repo.find_by_viewer(user_id)

    def list_by_special_event(self, event_id: int) -> list[Game]:
        """List all games linked to a given special event.

        Args:
            event_id: Special event ID.

        Returns:
            List of Game instances linked to this special event.
        """
        return self.repo.find_by_special_event(event_id)

    def admin_update(self, game_id: int, data: dict) -> Game:
        """Update a game's fields directly from the admin panel.

        Unlike :meth:`update`, this performs a direct field assignment of any
        provided column (including ``slug``, ``status``, and Discord identifiers)
        without slug regeneration, draft-only guards, or Discord embed syncing.
        Only a change of type follows on Discord, as with :meth:`update`: the
        channel moves to a category of that type and the role takes its color.

        Args:
            game_id: Game ID.
            data: Dictionary of fields to update.

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If the game doesn't exist.
            ValidationError: If a field value is invalid, including a
                ``gm_id`` that doesn't match an existing user.
        """
        game = self.get_by_id(game_id)

        if "gm_id" in data:
            try:
                self.user_service.get_by_id(data["gm_id"])
            except NotFoundError:
                raise ValidationError("GM user does not exist.", field="gm_id") from None

        try:
            # Slug is protected by update_from_dict; the admin may edit it explicitly.
            if "slug" in data:
                game.slug = data["slug"]
            old_type = game.type
            game.update_from_dict(data)
            # An archived game keeps the ids of its channel and role, which are deleted.
            on_discord = game.status != "archived" and (game.channel or game.role)
            if game.type != old_type and on_discord:
                self.outbox.enqueue("sync_game_type", {"game_id": game.id}, game_id=game.id)
            db.session.commit()
            logger.info(f"Game {game.id} updated via admin panel")
            return game
        except ValidationError:
            db.session.rollback()
            raise
        except Exception:
            db.session.rollback()
            logger.exception(f"Failed to admin-update game {game_id}")
            raise

    def get_by_id(self, game_id: int) -> Game:
        """Get game by ID.

        Args:
            game_id: Game ID.

        Returns:
            Game instance.

        Raises:
            NotFoundError: If game doesn't exist.
        """
        game = self.repo.get_by_id(game_id)
        if not game:
            raise NotFoundError(
                f"Game with id {game_id} not found",
                resource_type="Game",
                resource_id=game_id,
            )
        return game

    def get_by_slug(self, slug: str) -> Game:
        """Get game by slug.

        Args:
            slug: URL-safe game identifier.

        Returns:
            Game instance.

        Raises:
            NotFoundError: If game doesn't exist.
        """
        game = self.repo.get_by_slug(slug)
        if not game:
            raise NotFoundError(
                f"Game with slug '{slug}' not found",
                resource_type="Game",
                resource_id=slug,
            )
        return game

    def get_by_channel(self, channel_id: str) -> Optional[Game]:
        """Get the game associated with a Discord channel, if any.

        Args:
            channel_id: Discord channel ID.

        Returns:
            The matching Game, or None if the channel isn't a game channel.
        """
        return self.repo.get_by_channel(channel_id)

    def generate_slug(self, name: str, gm_name: str, exclude_slug: str | None = None) -> str:
        """Generate unique slug for a game.

        Args:
            name: Game name.
            gm_name: GM stable username (preferred) or display name (fallback).
            exclude_slug: Slug to exclude from uniqueness check (used when renaming a game).

        Returns:
            Unique URL-safe slug, capped at ``MAX_SLUG_LENGTH`` characters so the
            derived Discord role and channel names stay within Discord's limit.
        """
        existing_slugs = self.repo.get_all_slugs()
        if exclude_slug:
            existing_slugs.discard(exclude_slug)
        base_slug = slugify(f"{name}-par-{gm_name}", max_length=MAX_SLUG_LENGTH)
        slug = base_slug
        i = 2
        while slug in existing_slugs:
            slug = f"{base_slug}-{i}"
            i += 1
        return slug

    def parse_game_type(self, type_value: str) -> tuple[str, Optional[int]]:
        """Parse game type value from form.

        Args:
            type_value: Type string, possibly "specialevent-<id>".

        Returns:
            Tuple of (game_type, special_event_id).
        """
        special_event_id = None
        game_type = type_value

        if type_value and type_value.startswith("specialevent-"):
            try:
                special_event_id = int(type_value.split("-", 1)[1])
            except ValueError, IndexError:
                special_event_id = None
            game_type = "oneshot"  # all special events are treated as oneshots

        return game_type, special_event_id

    @staticmethod
    def _ensure_can_post_games(gm: User) -> None:
        """Ensure a GM is allowed to create or publish games.

        Args:
            gm: The GM user whose posting permission is checked.

        Raises:
            GamePostingBlockedError: If the GM has been blocked from posting.
        """
        if not getattr(gm, "can_post_games", True):
            raise GamePostingBlockedError(
                "This user is blocked from posting games.",
                user_id=gm.id,
            )

    @staticmethod
    def _validate_img_url(url: str | None) -> None:
        """Ensure a game's cover image URL, if set, is a well-formed https URL.

        Every visitor's browser loads it: never over plain http, which anyone on
        the way could read or swap.

        Args:
            url: URL to validate, or None/empty (always valid).

        Raises:
            ValidationError: If set but not an absolute https URL.
        """
        if not url:
            return
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValidationError(
                "img must be an absolute https URL.",
                field="img",
                details={"value": url},
            )

    def _build_game(self, data: dict, gm_id: str, status: str) -> Game:
        """Build a game from the form's data (no slug yet, not in the session).

        Args:
            data: Game data dictionary from form.
            gm_id: GM user ID.
            status: Initial status.

        Returns:
            The game.

        Raises:
            ValidationError: If data is invalid.
        """
        from core.utils.form_parsers import (
            get_ambience,
            get_classification,
            parse_restriction_tags,
        )

        game_type, special_event_id = self.parse_game_type(data["type"])
        self._validate_img_url(data.get("img"))
        return Game(
            name=data["name"],
            type=game_type,
            special_event_id=special_event_id,
            length=data["length"],
            gm_id=gm_id,
            system_id=data["system"],
            vtt_id=data.get("vtt") or None,
            description=data["description"],
            restriction=data["restriction"],
            party_size=data["party_size"],
            xp=data["xp"],
            date=parse_wall_clock_datetime(data["date"]),
            session_length=data["session_length"],
            frequency=data.get("frequency") or None,
            characters=data["characters"],
            classification=get_classification(data),
            ambience=get_ambience(data),
            complement=data.get("complement"),
            status=status,
            img=data.get("img"),
            party_selection="party_selection" in data,
            candidate_limit=self._parse_candidate_limit(data),
            restriction_tags=parse_restriction_tags(data),
            open_to_viewers="open_to_viewers" in data,
        )

    def create(
        self,
        data: dict,
        gm_id: str,
        status: str = "draft",
    ) -> Game:
        """Create a new game.

        Args:
            data: Game data dictionary from form.
            gm_id: GM user ID.
            status: Initial status (draft, open, closed). Discord resources are
                only created by :meth:`publish`.

        Returns:
            Created Game instance.

        Raises:
            ValidationError: If data is invalid.
            GamePostingBlockedError: If the GM is blocked from posting games.
        """
        # Enforce the posting block before any DB work (and fetch GM name for slug).
        gm = self.user_service.get_by_id(gm_id)
        self._ensure_can_post_games(gm)

        try:
            game = self._build_game(data, gm_id, status)

            # Generate unique slug
            game.slug = self.generate_slug(data["name"], gm.slug_name)

            # Add to session
            self.repo.add(game)
            db.session.flush()  # Ensure game.id is available

            logger.info(f"Game object created: {game.name} with slug {game.slug}")

            log_game_event(
                EVENT_ACTION_CREATE,
                game.id,
                f"Annonce créée avec le statut {game.status}.",
                user_id=game.gm_id,
            )
            db.session.commit()
            logger.info(f"Game saved in DB with ID: {game.id}")

            self._invalidate_dashboard_stats(game.gm_id)
            return game

        except ValidationError:
            db.session.rollback()
            raise
        except Exception:
            db.session.rollback()
            logger.exception("Failed to create game")
            raise

    def update(self, slug: str, data: dict, user_id: str | None = None) -> Game:
        """Update an existing game.

        With ``move_first_session`` in the data, the first session follows the
        game's date, in the same transaction, and its channel is told.

        Args:
            slug: Game slug.
            data: Updated game data.
            user_id: ID of the user performing the update.

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If game doesn't exist.
            ValidationError: If data is invalid, or (code ``FIRST_SESSION_LOCKED``)
                the first session cannot follow the date.
            SessionConflictError: If the moved session would overlap another one.
        """
        game = self.get_by_slug(slug)
        old_name = game.name

        try:
            self._validate_img_url(data.get("img"))
            type_changed = self._apply_type_and_name(game, data)
            self._apply_updatable_fields(game, data)
            session_moved = "move_first_session" in data and self._move_first_session(
                game, user_id
            )
            self._enqueue_announcement_refresh(game)
            if type_changed:
                self.outbox.enqueue("sync_game_type", {"game_id": game.id}, game_id=game.id)

            description = "Le contenu de l'annonce a été édité."
            if game.name != old_name:
                description += f" Nouveau nom : {game.name} (avant : {old_name})."
            log_game_event(EVENT_ACTION_EDIT, game.id, description, user_id=user_id)
            db.session.commit()
            if game.name != old_name or session_moved:
                self.session_service.invalidate_stats(game)
            logger.info(f"Game {game.id} changes saved")
            return game

        except ValidationError, SessionConflictError:
            db.session.rollback()
            raise
        except Exception:
            db.session.rollback()
            logger.exception(f"Failed to update game {game.id}")
            raise

    def _apply_type_and_name(self, game: Game, data: dict) -> bool:
        """Apply the requested type/name change.

        While a game is a draft, its type may be freely edited. Once published,
        it may only be switched between one-shot and campaign (a session growing
        beyond its planned scope, or a campaign trimmed down to a single session)
        — never into/out of a special event. The name may always change.

        Args:
            game: Game instance being updated (mutated in place).
            data: Submitted form data.

        Returns:
            True if the game's type changed post-publish, meaning its Discord
            channel/role need to be resynced.

        Raises:
            ValidationError: Code ``TYPE_LOCKED``, for a refused change.
        """
        self._apply_name(game, data.get("name", game.name))
        if game.status == "draft":
            game.type, game.special_event_id = self.parse_game_type(data["type"])
            return False

        if "type" not in data:
            return False

        game_type, special_event_id = self.parse_game_type(data["type"])
        if (
            game_type in ("oneshot", "campaign")
            and game_type != game.type
            and special_event_id is None
            and game.special_event_id is None
        ):
            game.type = game_type
            return True
        if (game_type, special_event_id) != (game.type, game.special_event_id):
            raise ValidationError(
                "A published game's special event cannot change.",
                field="type",
                code="TYPE_LOCKED",
            )
        return False

    def _apply_name(self, game: Game, name: str) -> None:
        """Rename a game: its slug follows and, once published, its Discord role and channel.

        Its announcement's link follows (the update refreshes the embed); older links
        to the former slug no longer lead to it.

        Args:
            game: Game instance being updated (mutated in place).
            name: Requested name.
        """
        if name == game.name:
            return
        game.name = name
        old_slug = game.slug
        gm = self.user_service.get_by_id(game.gm_id)
        slug = self.generate_slug(name, gm.slug_name, exclude_slug=old_slug)
        if slug == old_slug:
            return
        game.slug = slug
        if game.status == "draft":
            return
        self.outbox.enqueue("rename_game_resources", {"game_id": game.id}, game_id=game.id)

    def _apply_updatable_fields(self, game: Game, data: dict) -> None:
        """Assign the flat set of always-editable fields from submitted form data.

        Args:
            game: Game instance being updated (mutated in place).
            data: Submitted form data.
        """
        from core.utils.form_parsers import (
            get_ambience,
            get_classification,
            parse_restriction_tags,
        )

        game.system_id = data["system"]
        game.vtt_id = data.get("vtt") or None
        game.description = data["description"]
        game.date = parse_wall_clock_datetime(data["date"])
        game.length = data["length"]
        game.party_size = data["party_size"]
        game.party_selection = "party_selection" in data
        previous_limit = game.candidate_limit
        game.candidate_limit = self._parse_candidate_limit(data)
        if game.candidate_limit != previous_limit:
            self._close_if_limit_passed(game)
        game.xp = data["xp"]
        game.session_length = data["session_length"]
        game.frequency = data.get("frequency") or None
        game.characters = data["characters"]
        game.classification = get_classification(data)
        game.ambience = get_ambience(data)
        game.complement = data.get("complement")
        game.img = data.get("img")
        game.restriction = data["restriction"]
        game.restriction_tags = parse_restriction_tags(data)
        game.open_to_viewers = "open_to_viewers" in data

    @staticmethod
    def _parse_candidate_limit(data: dict) -> int | None:
        """Read the applicant limit of a game picking its players.

        Args:
            data: Submitted form data.

        Returns:
            The limit, or None without one (always so without ``party_selection``).

        Raises:
            ValidationError: Code ``CANDIDATE_LIMIT_TOO_LOW``: fewer applicants than seats.
        """
        limit = data.get("candidate_limit")
        if limit is None or "party_selection" not in data:
            return None
        if int(limit) < int(data["party_size"]):
            raise ValidationError(
                "The applicant limit cannot be lower than the number of seats.",
                field="candidate_limit",
                code="CANDIDATE_LIMIT_TOO_LOW",
            )
        return int(limit)

    def _close_if_limit_passed(self, game: Game) -> None:
        """Close an open game that already has as many applicants as its new limit.

        The caller refreshes the announcement and commits.

        Args:
            game: Game whose applicant limit was just changed.
        """
        limit = game.candidate_limit
        if game.status == "open" and limit is not None and len(game.players) >= limit:
            self._close_at_candidate_limit(game)

    @staticmethod
    def _close_at_candidate_limit(game: Game) -> None:
        """Close a game that reached its applicant limit, and log it (no commit).

        Args:
            game: Game to close.
        """
        game.status = "closed"
        log_game_event(
            EVENT_ACTION_EDIT,
            game.id,
            "Annonce fermée automatiquement après avoir atteint le nombre "
            f"max de candidatures ({game.candidate_limit}).",
        )
        logger.info(f"Game {game.id} closed: applicant limit reached")

    def _move_first_session(self, game: Game, user_id: str | None) -> bool:
        """Move a game's first session to the game's date, its length kept.

        Must be called before the commit carrying the new date. Only a session
        still to come moves, and never into the past: what was played stays.

        Args:
            game: Game whose date was just set.
            user_id: ID of the user performing the update.

        Returns:
            True if the session moved, False if it already starts at that date.

        Raises:
            ValidationError: Code ``FIRST_SESSION_LOCKED``: not open or closed, no
                session, the first one has started, or the date is past.
            SessionConflictError: If it would overlap another session.
        """
        now = now_utc()
        first = min(game.sessions, key=lambda session: session.start, default=None)
        if (
            game.status not in ("open", "closed")
            or first is None
            or first.start <= now
            or game.date <= now
        ):
            raise ValidationError(
                "The first session cannot follow the game's date.",
                field="move_first_session",
                code="FIRST_SESSION_LOCKED",
            )
        if first.start == game.date:
            return False
        self.session_service.update(
            first,
            game.date,
            game.date + (first.end - first.start),
            SessionChange(notify=True, actor_id=user_id, commit=False),
        )
        return True

    def _enqueue_announcement_refresh(self, game: Game) -> None:
        """Enqueue a refresh of the game's announcement embed, when it has one.

        Must be called before the commit carrying the change, so the refresh
        rides the same transaction.

        Args:
            game: Game whose announcement reflects the pending change.
        """
        if game.msg_id:
            self.outbox.enqueue_game_embed(game, "annonce")

    def _check_publishable(self, game: Game) -> None:
        """Refuse a publish the game's state does not allow.

        Args:
            game: Game to publish, its row locked.

        Raises:
            ValidationError: See :meth:`publish`.
            GamePostingBlockedError: If the game's GM is blocked from posting.
        """
        self._ensure_can_post_games(game.gm)

        if not self.rules.has_accepted(game.gm_id, RULES_GM):
            raise ValidationError(
                "The GM has not accepted the GMs' rules.", code="GM_RULES_NOT_ACCEPTED"
            )

        if game.msg_id:
            raise ValidationError("Game is already published.", field="status")

        # Accepted publishes are not repeated: the pending (or dead-lettered,
        # awaiting a retry) setup task is the publish in progress.
        if self.outbox.setup_status(game.id) in ("pending", "failed"):
            raise ValidationError(
                "Game publication is still in progress.", field="status", code="PUBLISH_PENDING"
            )

        if game.status == "closed":
            raise ValidationError(
                "Open the registrations before publishing.",
                field="status",
                code="REGISTRATIONS_CLOSED",
            )

        if len(game.players) >= game.party_size:
            raise ValidationError("Cannot publish a full game.", field="party_size")

    def publish(
        self,
        slug: str,
        silent: bool = False,
        user_id: str | None = None,
        allow_past_date: bool = False,
    ) -> Game:
        """Publish a game; its Discord side follows asynchronously, through the outbox.

        Validation and the state change are synchronous: the status, the first
        session (when publishing a draft) and one resumable
        ``setup_game_resources`` task commit together. The drain job then
        creates the role and channel, pins the details and posts the
        announcement (unless silent), retrying until done: once accepted, a
        publish eventually fully happens (see :meth:`discord_sync`). A silently
        published game can be published again to post its announcement, once its
        registrations are open (:meth:`reopen`).

        Args:
            slug: Game slug.
            silent: If True, don't send announcement (set to closed instead of open).
            user_id: ID of the user performing the publish.
            allow_past_date: If True, publish even when the game's start date is in
                the past (its first session would be created in the past).

        Returns:
            Published Game instance (its channel/role/announcement still pending).

        Raises:
            NotFoundError: If game doesn't exist.
            ValidationError: If the game is already published, full, or its
                previous publish is still being set up on Discord (code
                ``PUBLISH_PENDING``), if its registrations are closed (code
                ``REGISTRATIONS_CLOSED``), or if its GM has not accepted the GMs' rules
                (code ``GM_RULES_NOT_ACCEPTED``).
            GamePostingBlockedError: If the game's GM is blocked from posting.
            PastDateError: If the game's start date is in the past and
                ``allow_past_date`` is False.
        """
        game = self._lock_by_slug(slug)

        self._check_publishable(game)

        # Publishing a draft creates the first session at game.date: refuse to
        # place it in the past unless the caller has explicitly confirmed. A
        # re-publish (after a silent one) schedules nothing new.
        first_publish = game.status == "draft"
        if first_publish and not allow_past_date and game.date < now_utc():
            raise PastDateError("Game start date is in the past.", game_id=game.id)

        try:
            game.status = "closed" if silent else "open"
            if first_publish:
                self.session_service.create(
                    game,
                    game.date,
                    game.date + timedelta(hours=float(game.session_length)),
                    SessionChange(commit=False),
                )
            # Resources exist after an earlier (silent) publish; in direct-permission
            # mode game.role stays None by design, so the channel is the marker.
            setup = not game.channel
            if setup or not silent:
                self.outbox.enqueue_game_setup(game, setup=setup, announce=not silent)
            log_game_event(
                EVENT_ACTION_EDIT,
                game.id,
                (
                    "L'annonce a été publiée et ouverte."
                    if not silent
                    else "L'annonce a été ouverte silencieusement."
                ),
                user_id=user_id,
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            logger.exception(f"Failed to publish game {game.id}")
            raise

        if first_publish:
            self.session_service.invalidate_stats(game)
        logger.info(
            f"Game {game.id} published{' silently' if silent else ''}; Discord setup queued."
        )
        return game

    def discord_sync(self, game: Game) -> str | None:
        """State of a published game's Discord setup (channel, role, announcement).

        Args:
            game: Game to check.

        Returns:
            None for a draft; ``pending`` while the publish's setup task is queued
            or being retried, ``failed`` once it is dead-lettered (see
            :meth:`retry_discord_setup`), ``done`` otherwise.
        """
        if game.status == "draft":
            return None
        status = self.outbox.setup_status(game.id)
        return status if status in ("pending", "failed") else "done"

    def discord_retry(self, game: Game) -> SetupRetry | None:
        """What a game's GM may do about its failed Discord setup.

        Args:
            game: Game to check.

        Returns:
            The retries left, or None unless :meth:`discord_sync` is ``failed`` and the
            game still takes place.
        """
        if game.status in ("draft", "archived"):
            return None
        return self.outbox.setup_retry(game.id)

    def retry_discord_setup(self, slug: str, user_id: str) -> Game:
        """Try a game's failed Discord setup again, once, on behalf of its GM or an admin.

        Limited (attempts, delay, per member), unlike an admin's retry on the tasks page.

        Args:
            slug: Game slug.
            user_id: Who asks.

        Returns:
            The game, its setup pending.

        Raises:
            NotFoundError: If the game doesn't exist.
            ValidationError: ``INVALID_STATUS`` (draft or archived), or as
                ``DiscordOutboxService.requeue_failed_setup``.
            GamePostingBlockedError: If the game's GM is blocked from posting.
            RateLimitedError: If they retried too often, all games together.
        """
        game = self.get_by_slug(slug)
        self._ensure_published(game, "retry the Discord setup of")
        self._ensure_can_post_games(game.gm)
        try:
            self.outbox.requeue_failed_setup(game.id)
            self.rate_limits.hit(SETUP_RETRY_LIMIT, user_id)
            log_game_event(
                EVENT_ACTION_EDIT,
                game.id,
                "La création du salon Discord a été relancée.",
                user_id=user_id,
            )
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        logger.info(f"Discord setup of game {game.id} requeued by {user_id}")
        return game

    @staticmethod
    def display_date(game: Game, now: datetime | None = None) -> datetime:
        """The date a game card shows: when the game next plays, or last played.

        Args:
            game: Game whose sessions are read.
            now: Reference instant (default: now, UTC).

        Returns:
            The start of the next session; without one, of the latest past session;
            without any session (a draft, a game not started), the announced date.
        """
        now = now or now_utc()
        starts = [session.start for session in game.sessions]
        upcoming = [start for start in starts if start >= now]
        if upcoming:
            return min(upcoming)
        return max(starts) if starts else game.date

    def close(self, slug: str, user_id: str | None = None) -> Game:
        """Close a game to new registrations.

        Args:
            slug: Game slug.
            user_id: ID of the user performing the close.

        Returns:
            Updated Game instance.

        Idempotent: closing a closed game changes nothing.

        Raises:
            NotFoundError: If game doesn't exist.
            ValidationError: If the game is a draft (publish it instead) or archived
                (code ``INVALID_STATUS``).
        """
        game = self._lock_by_slug(slug)
        self._ensure_published(game, "close")
        if game.status == "closed":
            return game
        game.status = "closed"
        self._enqueue_announcement_refresh(game)

        log_game_event(
            EVENT_ACTION_EDIT, game.id, "L'annonce a été fermée aux inscriptions.", user_id=user_id
        )
        db.session.commit()
        logger.info(f"Game status for {game.id} has been updated to closed")
        return game

    def reopen(self, slug: str, user_id: str | None = None) -> Game:
        """Reopen a closed game.

        Args:
            slug: Game slug.
            user_id: ID of the user performing the reopen.

        Returns:
            Updated Game instance.

        Idempotent: reopening an open game changes nothing.

        Raises:
            NotFoundError: If game doesn't exist.
            ValidationError: If the game is a draft (publish it instead) or archived
                (code ``INVALID_STATUS``).
        """
        game = self._lock_by_slug(slug)
        self._ensure_published(game, "reopen")
        if game.status == "open":
            return game
        game.status = "open"
        self._enqueue_announcement_refresh(game)

        log_game_event(
            EVENT_ACTION_EDIT,
            game.id,
            "L'annonce a été ouverte aux inscriptions.",
            user_id=user_id,
        )
        db.session.commit()
        logger.info(f"Game status for {game.id} has been updated to open")
        return game

    @staticmethod
    def _ensure_published(game: Game, action: str) -> None:
        """Refuse a registration-status change on a draft or an archived game.

        A draft is opened by ``publish()`` (which creates its Discord resources),
        never by flipping its status; an archived game is final.

        Args:
            game: The game.
            action: The attempted action, for the error message.

        Raises:
            ValidationError: Code ``INVALID_STATUS``.
        """
        if game.status in ("draft", "archived"):
            raise ValidationError(
                f"Cannot {action} a game that is {game.status}.",
                field="status",
                code="INVALID_STATUS",
                details={"status": game.status},
            )

    def archive(self, slug: str, award_trophies: bool = True, user_id: str | None = None) -> None:
        """Archive a game and clean up Discord resources.

        Args:
            slug: Game slug.
            award_trophies: Whether to award trophies to participants. Forced
                to False if the game is still a draft or never had a single
                session scheduled — see Note.
            user_id: ID of the user performing the archive.

        Raises:
            NotFoundError: If game doesn't exist.

        Note:
            Idempotent: calling on an already-archived game is a no-op, preventing
            double trophy awards on duplicate form submissions or browser retries.
            ``game.trophies_awarded`` reflects what actually happened, not merely
            what was requested: it's only set once every recipient has been
            awarded successfully, so downstream aggregates (e.g. the
            special-event leaderboard) never see a game marked as awarded when
            some recipients didn't get their trophy.

            "Actually run" is approximated as "has at least one GameSession
            row", counting every session ever scheduled for the game
            regardless of whether its date has passed — not just those that
            started before the archive call. A GM archiving right after a
            session starts (before its scheduled ``end``) still counts as run.
        """
        game = self._lock_by_slug(slug)
        if game.status == "archived":
            return

        # Trophies are for games that were actually run. A draft never left
        # planning/review — regardless of who was force-added as a player,
        # it can't have been played — so never honor award_trophies for one,
        # even if the caller (a tampered form submission, since the UI hides
        # this toggle for drafts) asked for it. A published game (open or
        # closed) is trusted as-is even without a Discord channel (e.g. one
        # promoted directly via the admin panel). But a published game that
        # was cancelled before its first session (or archived right after
        # publishing) never got that far either, so it needs the same guard.
        if award_trophies and game.status == "draft":
            logger.warning(f"Ignoring award_trophies=True for game {game.id}: still a draft.")
            award_trophies = False
        elif award_trophies and not game.sessions:
            logger.warning(f"Ignoring award_trophies=True for game {game.id}: no sessions held.")
            award_trophies = False

        game.status = "archived"
        # Provisional: only flipped to True below once every recipient has
        # actually been awarded, so a partial failure never lies about what
        # happened.
        game.trophies_awarded = False
        GamePauseService.clear(game)
        self._enqueue_discord_cleanup(game)
        log_game_event(EVENT_ACTION_ARCHIVE, game.id, "L'annonce a été archivée.", user_id=user_id)
        db.session.commit()
        logger.info(f"Game status for {game.id} has been updated to archived")

        # Award trophies
        if award_trophies:
            if self._award_game_trophies(game):
                game.trophies_awarded = True
                msg = "Badges distribués."
            else:
                msg = "Échec de la distribution de certains badges."
        else:
            msg = "Badges non-distribués."
        log_game_event(EVENT_ACTION_EDIT, game.id, msg, user_id=user_id)
        db.session.commit()

        # Awarded badges + a now-archived game change everyone's stats.
        self._invalidate_dashboard_stats(game.gm_id, *(p.id for p in game.players))

    def award_trophies(self, game_id: int, user_id: str | None = None) -> Game:
        """Manually award trophies for an archived game that didn't get them.

        Lets an admin correct a GM's choice to skip trophies at archive time,
        without re-archiving the game. Restricted to archived games so it can
        never race with ``archive()``'s own trophy award (archiving is a
        no-op past the first call, so once a game is archived this is the
        only remaining path to award its trophies).

        Args:
            game_id: Game ID.
            user_id: ID of the admin performing the action.

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If game doesn't exist.
            ValidationError: If the game isn't archived yet.
            TrophiesAlreadyAwardedError: If trophies were already awarded for
                this game (at archive time or via a previous call).
            TrophyAwardFailedError: If one or more recipients couldn't be
                awarded their trophy; ``trophies_awarded`` stays False so the
                admin sees the failure and can retry.
        """
        game = self.get_by_id(game_id)
        if game.status != "archived":
            raise ValidationError(
                "Game must be archived before trophies can be awarded.",
                field="status",
            )
        if game.trophies_awarded:
            raise TrophiesAlreadyAwardedError(
                "Trophies have already been awarded for this game.",
                game_id=game.id,
            )

        if not self._award_game_trophies(game):
            raise TrophyAwardFailedError(
                "Some trophies could not be awarded. Please try again.",
                game_id=game.id,
            )

        game.trophies_awarded = True
        log_game_event(
            EVENT_ACTION_EDIT, game.id, "Badges distribués manuellement.", user_id=user_id
        )
        db.session.commit()
        logger.info(f"Trophies manually awarded for game {game.id}")

        self._invalidate_dashboard_stats(game.gm_id, *(p.id for p in game.players))
        return game

    def _trophy_recipients(self, game: Game) -> list[tuple[str, int]]:
        """Build the (user_id, trophy_id) pairs for a game's GM and players.

        Args:
            game: Game instance.

        Returns:
            List of (user_id, trophy_id) pairs, or an empty list if the
            game's type has no configured trophy.
        """
        gm_trophy, player_trophy = _TROPHY_MAP_BY_GAME_TYPE.get(game.type, (None, None))
        if not gm_trophy:
            return []
        recipients = [(game.gm.id, gm_trophy)]
        recipients += [(user.id, player_trophy) for user in game.players]
        return recipients

    def _award_game_trophies(self, game: Game) -> bool:
        """Award trophies to GM and players.

        Each recipient is attempted independently (one failure doesn't stop
        the rest, mirroring ``_revoke_game_trophies``), so callers can tell
        whether *every* recipient actually got their trophy before persisting
        ``game.trophies_awarded``.

        Note:
            Not idempotent per recipient: these are non-unique trophies
            (quantity-counted), so retrying after a partial failure re-awards
            — and thus double-counts — recipients who already succeeded.
            Acceptable since failures here are rare transient DB errors; a
            full fix would need per-(game, user, trophy) award tracking.

        Args:
            game: Game instance.

        Returns:
            True if every recipient was awarded successfully, False if any
            award failed (already logged).
        """
        recipients = self._trophy_recipients(game)
        all_succeeded = True
        for user_id, trophy_id in recipients:
            try:
                self.trophy_service.award(user_id=user_id, trophy_id=trophy_id)
            except Exception:
                # Each award commits on its own: this drops the failed one only, and
                # keeps the session usable for the caller's commit (and its event).
                db.session.rollback()
                logger.exception(
                    f"Failed to award trophy {trophy_id} to user {user_id} for game {game.id}"
                )
                all_succeeded = False
        return all_succeeded

    def revoke_trophies(self, game_id: int, user_id: str | None = None) -> Game:
        """Manually revoke trophies previously awarded for an archived game.

        Lets an admin undo a mistaken trophy award (whether granted at archive
        time or via ``award_trophies()``) without deleting the game. Restricted
        to archived games with ``trophies_awarded`` set, mirroring
        ``award_trophies()``'s guard so the two actions can't race each other.

        Args:
            game_id: Game ID.
            user_id: ID of the admin performing the action.

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If game doesn't exist.
            ValidationError: If the game isn't archived yet.
            TrophiesNotAwardedError: If trophies haven't been awarded for this
                game, so there is nothing to revoke.
        """
        game = self.get_by_id(game_id)
        if game.status != "archived":
            raise ValidationError(
                "Game must be archived before trophies can be revoked.",
                field="status",
            )
        if not game.trophies_awarded:
            raise TrophiesNotAwardedError(
                "Trophies have not been awarded for this game.",
                game_id=game.id,
            )

        self._revoke_game_trophies(game)
        game.trophies_awarded = False
        log_game_event(EVENT_ACTION_EDIT, game.id, "Badges retirés manuellement.", user_id=user_id)
        db.session.commit()
        logger.info(f"Trophies manually revoked for game {game.id}")

        self._invalidate_dashboard_stats(game.gm_id, *(p.id for p in game.players))
        return game

    def _revoke_game_trophies(self, game: Game) -> None:
        """Revoke trophies from GM and players.

        Missing associations (e.g. a player who never actually received the
        trophy because ``_award_game_trophies`` failed for them) are skipped
        rather than aborting the rest of the revocation. Each revoke commits on
        its own, so a failed one is rolled back (like ``_award_game_trophies``):
        the session stays usable for the caller's commit and its event.

        Args:
            game: Game instance.
        """
        for user_id, trophy_id in self._trophy_recipients(game):
            try:
                self.trophy_service.decrement_user_trophy(user_id=user_id, trophy_id=trophy_id)
            except NotFoundError:
                logger.debug(f"User {user_id} had no trophy {trophy_id} to revoke")
            except Exception:
                db.session.rollback()
                logger.exception(
                    f"Failed to revoke trophy {trophy_id} from user {user_id} for game {game.id}"
                )

    def _enqueue_discord_cleanup(self, game: Game) -> None:
        """Enqueue the deletion of an archived game's channel, role and announcement.

        The resource ids are captured now (the resources are being destroyed and
        nothing recreates them), so the tasks don't depend on the game row.

        Args:
            game: Game being archived (uncommitted).
        """
        if game.channel:
            self.outbox.enqueue(
                "delete_game_channel", {"channel_id": game.channel}, game_id=game.id
            )
        # Direct-permission games have no role (per-member overwrites go with the channel).
        if game.role:
            self.outbox.enqueue("delete_role", {"role_id": game.role}, game_id=game.id)
        if game.msg_id:
            self.outbox.enqueue(
                "delete_message",
                {
                    "message_id": game.msg_id,
                    "channel_id": self.settings_service.get("POSTS_CHANNEL_ID"),
                },
                game_id=game.id,
            )
            game.msg_id = None

    def _auto_close_if_full(self, game: Game) -> None:
        """Close the game and update the Discord embed if it has reached capacity.

        A game picking its players closes when it reaches its applicant limit, if
        it has one. Only then, not past it: a GM who reopens it takes more.

        Args:
            game: Locked game instance.
        """
        if game.party_selection:
            if game.status == "open" and len(game.players) == game.candidate_limit:
                self._close_at_candidate_limit(game)
                self._enqueue_announcement_refresh(game)
            return
        if len(game.players) < game.party_size:
            return

        game.status = "closed"
        self._enqueue_announcement_refresh(game)
        log_game_event(
            EVENT_ACTION_EDIT,
            game.id,
            "Annonce fermée automatiquement après avoir atteint le nombre "
            f"max de joueur·euses ({game.party_size}).",
        )
        logger.info(f"Game status for {game.id} has been updated to closed")

    def _auto_reopen_if_space(self, game: Game) -> bool:
        """Reopen a game that was auto-closed once a seat frees up.

        Mirror of :meth:`_auto_close_if_full`. Party-selection games are never
        reopened automatically (the GM curates the roster), nor are silently
        published ones: they never were offered to players.

        Args:
            game: Game instance a player was just removed from.

        Returns:
            True if the game was reopened, False otherwise.
        """
        if game.status != "closed" or len(game.players) >= game.party_size or game.party_selection:
            return False
        # A publish whose announcement is still queued counts as announced.
        if not game.msg_id and not self.outbox.announcement_queued(game.id):
            return False

        game.status = "open"
        log_game_event(
            EVENT_ACTION_EDIT,
            game.id,
            "Annonce rouverte automatiquement après désinscription.",
        )
        return True

    def _validate_registration(
        self, game: Game, user: User, force: bool, skip_schedule_check: bool = False
    ) -> None:
        """Validate that a user may register for a game.

        Args:
            game: Locked game instance.
            user: User attempting to register.
            force: If True, bypass capacity and status checks.
            skip_schedule_check: If True, bypass the schedule-conflict check (a
                trusted GM/admin override, independent of ``force`` since ``force``
                also covers the untrusted "party selection" auto-bypass).
                Without it, a closed game with an applicant limit is refused
                whatever ``force`` says.

        Raises:
            DuplicateRegistrationError: If the user is already registered.
            GameFullError: If the game is at capacity and force is False.
            GameClosedError: If the game is closed and force is False, or it has an
                applicant limit and skip_schedule_check is False.
            ScheduleConflictError: If the user already has another game scheduled
                at an overlapping time and skip_schedule_check is False.
        """
        if user in game.players:
            raise DuplicateRegistrationError(
                "User is already registered for this game.",
                game_id=game.id,
                user_id=user.id,
            )

        if len(game.players) >= game.party_size and not force:
            raise GameFullError(
                "Game is full.",
                game_id=game.id,
                max_players=game.party_size,
            )

        limited = game.party_selection and game.candidate_limit is not None
        if game.status == "closed" and (not force or (limited and not skip_schedule_check)):
            raise GameClosedError(
                "Game is closed for registration.",
                game_id=game.id,
            )

        if not skip_schedule_check:
            conflict = self._find_schedule_conflict(user, game)
            if conflict:
                raise ScheduleConflictError(
                    "User already has another game scheduled at an overlapping time.",
                    game_id=game.id,
                    user_id=user.id,
                    conflicting_game_id=conflict.id,
                )

    @staticmethod
    def _game_time_windows(game: Game) -> list[tuple[datetime, datetime]]:
        """Return the time windows a game occupies, for schedule-conflict checks.

        Always includes the announced ``date``/``session_length`` window, plus any
        additional scheduled ``GameSession`` rows (a campaign's later sessions).

        Args:
            game: Game instance.

        Returns:
            List of (start, end) datetime tuples.
        """
        windows = [(game.date, game.date + timedelta(hours=float(game.session_length)))]
        windows.extend((s.start, s.end) for s in game.sessions)
        return windows

    def _find_schedule_conflict(self, user: User, game: Game) -> Game | None:
        """Find another active game of the user that overlaps this game's schedule.

        Checks every non-draft, non-archived game the user is involved in —
        whether they GM it or play in it — since either role double-books them.

        Args:
            user: Candidate player.
            game: Game the user is trying to register for.

        Returns:
            The first conflicting Game, or None if the schedule is clear.
        """
        target_windows = self._game_time_windows(game)
        for other in self.repo.find_schedule_relevant_games(user.id):
            if other.id == game.id or other.status == "archived":
                continue
            for t_start, t_end in target_windows:
                for o_start, o_end in self._game_time_windows(other):
                    if intervals_overlap(t_start, t_end, o_start, o_end):
                        return other
        return None

    def _log_registration_event(self, game: Game, user: User, *, added_by_gm: bool) -> None:
        """Log a registration event, distinguishing self-registration from a GM add.

        Args:
            game: Game the user was registered to.
            user: User that was registered.
            added_by_gm: Whether the GM added them (they signed up otherwise).
        """
        msg = (
            "Le·a joueur·euse a été ajouté·e à la partie par le MJ."
            if added_by_gm
            else "Le·a joueur·euse s'est inscrit·e sur l'annonce."
        )
        log_game_event(EVENT_ACTION_REGISTER, game.id, msg, user_id=user.id)

    def delete(self, slug: str) -> None:
        """Delete a draft permanently, with the players the GM already added.

        A published game is archived instead: it has Discord resources to remove
        and a place in the members' history.

        Args:
            slug: Game slug.

        Raises:
            NotFoundError: If game doesn't exist.
            ValidationError: If it is not a draft (code ``INVALID_STATUS``).
        """
        game = self._lock_by_slug(slug)
        if game.status != "draft":
            raise ValidationError(
                "Only a draft can be deleted; archive the game instead.",
                field="status",
                code="INVALID_STATUS",
                details={"status": game.status},
            )
        affected = [game.gm_id, *(p.id for p in game.players)]
        game_id = game.id
        self.delete_draft(game)
        db.session.commit()
        logger.info(f"Game {game_id} has been deleted.")
        self._invalidate_dashboard_stats(*affected)

    def delete_draft(self, game: Game) -> None:
        """Delete a draft and what refers to it, in the caller's transaction.

        Args:
            game: The draft.
        """
        game.players = []
        self.viewer_repo.delete_for_game(game.id)
        for session in game.sessions:
            db.session.delete(session)
        db.session.flush()
        self.repo.delete_by_id(game.id)

    def _add_player(self, game: Game, user: User) -> None:
        """Add a player to a locked game, and queue what Discord must follow (no commit).

        A player is a stronger relationship than a spectator follow: theirs is
        dropped (mirrors the symmetric guard in :meth:`follow`).

        Args:
            game: Game whose row is locked.
            user: The new player.
        """
        game.players.append(user)
        # An archived game's Discord resources are gone and its status is
        # final: an admin's after-the-fact roster fix only corrects the record.
        if game.status != "archived":
            self._auto_close_if_full(game)
            self.outbox.enqueue_grant_access(game, user.id)
            self.outbox.enqueue_game_embed(game, "register", player=user.id)
        viewer = self.viewer_repo.get(game.id, user.id)
        if viewer is not None:
            self.viewer_repo.delete(viewer)

    def register_player(
        self,
        slug: str,
        user_id: str,
        force: bool = False,
        skip_schedule_check: bool = False,
    ) -> Game:
        """Register a player to a game (concurrent-safe).

        A player is a stronger relationship than a spectator follow, so any
        existing viewer follow for this user on this game is dropped —
        a user is never tracked as both at once.

        Args:
            slug: Game slug.
            user_id: User ID to register.
            force: If True, bypass capacity and status checks.
            skip_schedule_check: If True, bypass the schedule-conflict check (used
                for a trusted GM/admin override; ``force`` alone is not a reliable
                trust signal since it is also set for the untrusted "party
                selection" auto-bypass on public self-registration).

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If game doesn't exist.
            DuplicateRegistrationError: If user is already registered.
            GameFullError: If game is at capacity and force is False.
            GameClosedError: If game is closed and force is False.
            ScheduleConflictError: If the user already has another game at an
                overlapping time and skip_schedule_check is False.
        """
        game = self.get_by_slug(slug)
        user = self.user_service.get_by_id(user_id)

        try:
            # Lock the game row for update
            locked_game = self.repo.get_for_update(game.id)
            if not locked_game:
                raise NotFoundError(
                    f"Game with id {game.id} not found",
                    resource_type="Game",
                    resource_id=game.id,
                )

            if not skip_schedule_check:
                # Also lock the user row: the schedule-conflict check below reads
                # the user's *other* games via a plain SELECT, so without this
                # lock two concurrent registrations for different overlapping
                # games could both read a clean schedule and commit before
                # either sees the other's new registration.
                user = self.user_service.get_for_update(user.id)

            self._validate_registration(locked_game, user, force, skip_schedule_check)

            self._add_player(locked_game, user)
            self._log_registration_event(locked_game, user, added_by_gm=skip_schedule_check)
            db.session.commit()
            logger.info(f"User {user.id} registered to Game {locked_game.id}")

            self._invalidate_dashboard_stats(user.id, locked_game.gm_id)
            return locked_game

        except (
            DuplicateRegistrationError,
            GameFullError,
            GameClosedError,
            ScheduleConflictError,
        ):
            db.session.rollback()
            raise
        except SQLAlchemyError:
            db.session.rollback()
            logger.exception("Failed to register user due to DB error.")
            raise

    def unregister_player(self, slug: str, user_id: str) -> Game:
        """Unregister a player from a game.

        Args:
            slug: Game slug.
            user_id: User ID to unregister.

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If game or user doesn't exist.
            ValidationError: If user is not registered (code ``NOT_REGISTERED``).
        """
        game = self._lock_by_slug(slug)
        user = self.user_service.get_by_id(user_id)

        if user not in game.players:
            raise ValidationError(
                "User is not registered for this game.",
                field="user_id",
                code="NOT_REGISTERED",
            )

        game.players.remove(user)
        # Archived: record-only correction (see ``register_player``).
        if game.status != "archived":
            if self._auto_reopen_if_space(game):
                # Title and register button of the announcement reflect the status.
                self._enqueue_announcement_refresh(game)
            self.outbox.enqueue_revoke_access(game, user.id)
        log_game_event(
            EVENT_ACTION_UNREGISTER,
            game.id,
            "Le·a joueur·euse a été désinscrit·e de l'annonce.",
            user_id=user.id,
        )
        db.session.commit()
        logger.info(f"User {user.id} removed from Game {game.id}")

        self._invalidate_dashboard_stats(user.id, game.gm_id)
        return game

    def register_self(self, slug: str, user_id: str) -> Game:
        """Register the caller to a game (a player signing up on their own).

        The rules of a self-registration, shared by the website and the API:
        the club's rules accepted; only a published, not archived game; never its own GM; capacity and
        status are bypassed when the GM picks the players (``party_selection``),
        except the closed status of a game with an applicant limit;
        the schedule-conflict check always applies.

        Args:
            slug: Game slug.
            user_id: The registering user.

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If the game or user doesn't exist.
            ValidationError: Code ``GM_CANNOT_REGISTER`` for the game's own GM,
                ``RULES_NOT_ACCEPTED`` before the club's rules are accepted.
            GameClosedError: If the game is a draft or archived, or closed (unless
                ``party_selection`` without an applicant limit).
            GameFullError: If the game is full (unless ``party_selection``).
            DuplicateRegistrationError: If the user is already registered.
            ScheduleConflictError: If the user has another game at an overlapping time.
        """
        game = self.get_by_slug(slug)
        if game.gm_id == user_id:
            raise ValidationError(
                "The GM cannot register to their own game.",
                field="user_id",
                code="GM_CANNOT_REGISTER",
            )
        if game.status in ("draft", "archived"):
            raise GameClosedError("Game is not open for registration.", game_id=game.id)
        if not self.rules.has_accepted(user_id, RULES_GENERAL):
            raise ValidationError(
                "Accept the club's rules before registering.", code="RULES_NOT_ACCEPTED"
            )
        return self.register_player(slug, user_id, force=game.party_selection)

    def add_player(self, slug: str, user_id: str, allow_archived: bool = False) -> Game:
        """Add a member to a game on behalf of its GM or an admin (trusted add).

        The caller's authorization (GM of the game, or admin) is checked by the
        presentation layer. Capacity, status and schedule checks are bypassed;
        the member must hold the Discord player role. Unknown Discord ids get a
        user row on the fly.

        Args:
            slug: Game slug.
            user_id: Discord id of the member to add.
            allow_archived: Admin override: also correct an archived game's
                roster (record only: no Discord access, no status change).

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If the game doesn't exist.
            ValidationError: Code ``GAME_ARCHIVED`` (unless ``allow_archived``),
                ``GM_CANNOT_REGISTER`` (the game's own GM) or ``NOT_A_PLAYER`` (no
                Discord player role).
            DuplicateRegistrationError: If the member is already registered.
        """
        game = self.get_by_slug(slug)
        if not allow_archived:
            self._ensure_not_archived(game)
        if game.gm_id == user_id:
            raise ValidationError(
                "The GM cannot register to their own game.",
                field="user_id",
                code="GM_CANNOT_REGISTER",
            )
        user, created = self.user_service.get_or_create(str(user_id))
        if created:
            logger.info(f"User {user.id} created in database")
        user.refresh_roles()
        if not user.is_player:
            raise ValidationError(
                "This member is not a player on the Discord server.",
                field="user_id",
                code="NOT_A_PLAYER",
            )
        return self.register_player(slug, user.id, force=True, skip_schedule_check=True)

    def remove_player(self, slug: str, user_id: str, allow_archived: bool = False) -> Game:
        """Remove a player from a game (self-unregistration or a GM/admin removal).

        Args:
            slug: Game slug.
            user_id: The player to remove.
            allow_archived: Admin override: also correct an archived game's
                roster (record only: no Discord access change).

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If the game or user doesn't exist.
            ValidationError: Code ``GAME_ARCHIVED`` (the roster of an archived game
                is final, unless ``allow_archived``), or if the user is not registered.
        """
        if not allow_archived:
            self._ensure_not_archived(self.get_by_slug(slug))
        return self.unregister_player(slug, user_id)

    @staticmethod
    def _ensure_not_archived(game: Game) -> None:
        """Refuse a roster change on an archived game (code ``GAME_ARCHIVED``)."""
        if game.status == "archived":
            raise ValidationError(
                "The players of an archived game cannot change.",
                field="status",
                code="GAME_ARCHIVED",
            )

    def notify_players(self, slug: str, message: str, user_id: str | None = None) -> Game:
        """Notify a game's players by posting a message in its Discord channel.

        Replaces the GM's manual role mention: the message is posted in the game
        channel and pings the dedicated player role (role mode) or every registered
        player individually (direct-permission mode).

        Args:
            slug: Game slug.
            message: Free-text message written by the GM.
            user_id: ID of the user sending the notification.

        Returns:
            The Game instance.

        Raises:
            NotFoundError: If the game doesn't exist.
            ValidationError: If the message is empty, the game has no channel (or is
                archived, its channel deleted), or the message (with mentions added)
                exceeds Discord's length limit.
            RateLimitedError: If the sender notified players too often.
            DiscordAPIError: If the Discord request fails.
        """
        from core.utils.game_embeds import build_notify_content

        game = self.get_by_slug(slug)

        cleaned = (message or "").strip()
        if not cleaned:
            raise ValidationError("Notification message is required.", field="message")
        # An archived game keeps the id of its channel, which is deleted.
        if not game.channel or game.status == "archived":
            raise ValidationError("Game has no Discord channel.", field="channel")

        content = build_notify_content(game, cleaned)
        if len(content) > DISCORD_MESSAGE_MAX_LENGTH:
            overflow = len(content) - DISCORD_MESSAGE_MAX_LENGTH
            raise ValidationError(
                "Notification message is too long once mentions are added.",
                field="message",
                code="MESSAGE_TOO_LONG",
                details={"overflow": overflow, "limit": DISCORD_MESSAGE_MAX_LENGTH},
            )

        if user_id is not None:
            self.rate_limits.hit(NOTIFY_LIMIT, user_id)
        self.discord.send_message(
            content,
            game.channel,
            allowed_mentions={"parse": ["users", "roles"]},
        )
        logger.info(f"Notification posted in channel {game.channel} for game {game.id}")
        log_game_event(
            EVENT_ACTION_EDIT,
            game.id,
            "Le MJ a notifié les joueur·euses dans le salon.",
            user_id=user_id,
            commit=True,
        )

        return game

    def send_alert(
        self, slug: str, message: str, user_id: str, details: AlertDetails | None = None
    ) -> Game:
        """Report a problem on a game to the admins (the "Signaler" button).

        It becomes a task of their todo, and an anonymous ``alert`` event of the
        game: its GM only learns that a report was made, not about whom. Who may report (the game's
        GM, an admin or a registered player) is checked by the caller.

        Args:
            slug: Game slug.
            message: What happened, written by the reporter.
            user_id: ID of the reporter.
            details: The reason, person and session concerned, if given.

        Returns:
            The Game instance.

        Raises:
            NotFoundError: If the game doesn't exist.
            ValidationError: If the message is empty or too long, the reason
                unknown (``field: reason``), the person concerned neither the GM
                nor a player, or the reporter (``field: target_id``), or the
                session not the game's (``field: session_id``).
            RateLimitedError: If the reporter reported too often.
        """
        game = self.get_by_slug(slug)
        cleaned = (message or "").strip()
        if not cleaned:
            raise ValidationError("Alert message is required.", field="message")
        if len(cleaned) > ALERT_MESSAGE_MAX_LENGTH:
            raise ValidationError(
                "Alert message is too long.",
                field="message",
                code="MESSAGE_TOO_LONG",
                details={"limit": ALERT_MESSAGE_MAX_LENGTH},
            )
        report = self._report(game, cleaned, user_id, details or AlertDetails())
        self.rate_limits.hit(ALERT_LIMIT, user_id)
        self.todos.add_report(report)
        log_game_event(EVENT_ACTION_ALERT, game.id, "Un signalement a été fait.")
        db.session.commit()
        return game

    @staticmethod
    def _report(game: Game, message: str, user_id: str, details: AlertDetails) -> TodoReport:
        """Check a report's details against the game and word them for the admins.

        Args:
            game: The game reported on.
            message: What happened.
            user_id: ID of the reporter.
            details: What the reporter said the report is about.

        Returns:
            The report.

        Raises:
            ValidationError: Unknown reason, person or session (see ``send_alert``).
        """
        if details.reason is not None and details.reason not in ALERT_REASONS:
            raise ValidationError("Unknown alert reason.", field="reason")
        target_role = None
        facts = [
            f"Partie : {game.name}",
            f"Rôle de l'auteur·ice du signalement : {_role_in_game(game, user_id)}",
        ]
        if details.target_id is not None:
            people = {game.gm_id} | {player.id for player in game.players}
            if details.target_id not in people or details.target_id == user_id:
                raise ValidationError(
                    "The person concerned must be the game's GM or one of its players.",
                    field="target_id",
                )
            target_role = _role_in_game(game, details.target_id)
        if details.session_id is not None:
            session = next((s for s in game.sessions if s.id == details.session_id), None)
            if session is None:
                raise ValidationError("The session is not one of the game's.", field="session_id")
            facts.append(f"Session concernée : {format_human(session.start)}")
        links = ({"kind": "game", "url": f"/annonces/{game.slug}/"},)
        return TodoReport(
            report_title(details.reason),
            message,
            user_id,
            details.target_id,
            target_role,
            tuple(facts),
            links + discord_link("channel", game.channel),
        )

    def carry_over_players(self, slug: str, source_slug: str, user_ids: list[str]) -> Game:
        """Register some of a campaign's players on the one-shot branched off it.

        The roster step of "One-shot ponctuel": only the source game's current
        players are carried over (any other id is ignored), past the capacity,
        status and schedule checks (a GM-curated table, like ``add_player``).
        Someone already registered is skipped; a failure for one player is
        logged and does not stop the others. The caller checks that the user
        may manage the new game.

        Args:
            slug: Slug of the new one-shot.
            source_slug: Slug of the campaign it was branched from.
            user_ids: The players to carry over.

        Returns:
            The updated one-shot.

        Raises:
            NotFoundError: If either game doesn't exist.
        """
        source = self.get_by_slug(source_slug)
        source_player_ids = {player.id for player in source.players}
        for user_id in dict.fromkeys(user_ids):
            if user_id not in source_player_ids:
                continue
            try:
                self.register_player(slug, user_id, force=True, skip_schedule_check=True)
            except DuplicateRegistrationError:
                continue
            except QuestMasterError as e:
                logger.warning(f"Failed to carry over player {user_id} to {slug}: {e}")
        return self.get_by_slug(slug)

    def clone(self, slug: str) -> dict:
        """Clone a game (return data dict for form prefill).

        Args:
            slug: Game slug to clone.

        Returns:
            Dict with game data for form.

        Raises:
            NotFoundError: If game doesn't exist.
        """
        game = self.get_by_slug(slug)
        return game.to_dict(include_relationships=False)

    def new_game_defaults(self, user_id: str) -> dict:
        """The game form's starting values for a new game by this user.

        The user's saved defaults (on their profile) where set and still valid
        (a deleted system or VTT is dropped), else the application's.

        Args:
            user_id: The user about to create a game.

        Returns:
            Every field of ``core.utils.game_form_defaults.ALL_FIELDS``, under
            the form's names (``system``, ``vtt``).

        Raises:
            NotFoundError: If the user doesn't exist.
        """
        from core.services.system import SystemService
        from core.services.vtt import VttService
        from core.utils.game_form_defaults import resolve_game_form_defaults

        return resolve_game_form_defaults(
            user=self.user_service.get_by_id(user_id),
            systems=SystemService().get_all(),
            vtts=VttService().get_all(),
        )

    def branch_defaults(self, slug: str, user_id: str) -> dict:
        """The form's starting values for a one-shot branched off a campaign.

        "One-shot ponctuel" starts like a new game (none of the campaign's
        name, description, restriction...), carrying over only its structure:
        same system and VTT, a one-shot picked by the GM, and as many seats as
        the campaign has players (the user's or the app's default when it has
        none: an empty campaign should not shrink the table to one).

        Args:
            slug: The campaign's slug.
            user_id: The user branching it (their saved defaults apply).

        Returns:
            The fields of :meth:`new_game_defaults`.

        Raises:
            NotFoundError: If the game or the user doesn't exist.
            GameNotBranchableError: If the game is not a published campaign.
        """
        game = self.get_by_slug(slug)
        self.ensure_branchable(game)
        defaults = self.new_game_defaults(user_id)
        defaults.update(
            type="oneshot",
            system=game.system_id,
            vtt=game.vtt_id,
            party_selection=True,
        )
        if game.players:
            defaults["party_size"] = len(game.players)
        return defaults

    @staticmethod
    def ensure_branchable(game: Game) -> None:
        """Refuse to branch anything but a published campaign into a one-shot.

        Args:
            game: The candidate source game.

        Raises:
            GameNotBranchableError: If it is a one-shot, a draft or archived.
        """
        if game.type != "campaign" or game.status in ("draft", "archived"):
            raise GameNotBranchableError(
                "Only a published campaign can be branched into a one-shot.",
                game_id=game.id,
            )

    def is_player(self, game: Game, user_id: str) -> bool:
        """Check if a user is registered as a player in a game.

        Args:
            game: Game instance.
            user_id: User ID to check.

        Returns:
            True if the user is a registered player.
        """
        return any(p.id == user_id for p in game.players)

    def list_viewers(self, game_id: int) -> list[GameViewer]:
        """List everyone following a game as a spectator (admin visibility).

        Args:
            game_id: Game ID.

        Returns:
            List of GameViewer instances with ``user`` eager-loaded, ordered
            by the follower's name.
        """
        return self.viewer_repo.list_for_game(game_id)

    def follow(self, slug: str, user_id: str) -> Game:
        """Follow a game as a viewer (spectator agenda-only signal).

        Purely feeds the follower's own dashboard agenda — it never notifies
        the GM, nor adds the follower to the game's roster, role, or channel.
        Idempotent: following an already-followed game is a no-op.

        Args:
            slug: Game slug.
            user_id: User ID to follow as.

        Returns:
            The Game instance.

        Raises:
            NotFoundError: If the game doesn't exist.
            ValidationError: If the game isn't open to viewers, or the user
                is the GM or a registered player (both already track it).
        """
        game = self.get_by_slug(slug)

        if not game.open_to_viewers:
            raise ValidationError("Game is not open to viewers.", field="open_to_viewers")
        if user_id == game.gm_id or self.is_player(game, user_id):
            raise ValidationError(
                "GM and registered players already track this game.", field="user_id"
            )

        if self.viewer_repo.get(game.id, user_id) is None:
            self.viewer_repo.add(GameViewer(game_id=game.id, user_id=user_id))
            db.session.commit()
            logger.info(f"User {user_id} started following Game {game.id} as a viewer")
            self._invalidate_dashboard_stats(user_id)

        return game

    def unfollow(self, slug: str, user_id: str) -> Game:
        """Stop following a game as a viewer.

        Idempotent: unfollowing a game not currently followed is a no-op.

        Args:
            slug: Game slug.
            user_id: User ID to unfollow as.

        Returns:
            The Game instance.

        Raises:
            NotFoundError: If the game doesn't exist.
        """
        game = self.get_by_slug(slug)

        viewer = self.viewer_repo.get(game.id, user_id)
        if viewer is not None:
            self.viewer_repo.delete(viewer)
            db.session.commit()
            logger.info(f"User {user_id} stopped following Game {game.id} as a viewer")
            self._invalidate_dashboard_stats(user_id)

        return game

    def search(
        self,
        filters: dict,
        page: int = 1,
        per_page: int = 20,
        user_payload: Optional[dict] = None,
    ) -> Pagination[Game]:
        """Search games with filters.

        Args:
            filters: Search filters dict (``GameRepository.search``); ``fit``
                is ``{"user_id", "criteria"}`` here, read from the member's
                player preferences.
            page: Page number.
            per_page: Items per page.
            user_payload: User auth payload.

        Returns:
            Pagination of matching games.

        Raises:
            NotFoundError: If ``fit``'s user does not exist.
        """
        if filters.get("fit"):
            fit = filters["fit"]
            filters = {
                **filters,
                "fit": self.player_preferences.fit_filter(fit["user_id"], fit["criteria"]),
            }
        return self.repo.search(filters, page, per_page, user_payload)
