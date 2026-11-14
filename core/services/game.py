"""Game service for business logic."""

import logging
from datetime import datetime, timedelta
from typing import Optional
from urllib.parse import urlparse

from slugify import slugify
from sqlalchemy.exc import SQLAlchemyError

from config.constants import (
    BADGE_CAMPAIGN_GM_ID,
    BADGE_CAMPAIGN_ID,
    BADGE_OS_GM_ID,
    BADGE_OS_ID,
    DISCORD_MESSAGE_MAX_LENGTH,
    MAX_SLUG_LENGTH,
    PLAYER_ROLE_PERMISSION,
)
from core.exceptions import (
    DuplicateRegistrationError,
    GameClosedError,
    GameFullError,
    GamePostingBlockedError,
    NotFoundError,
    PastDateError,
    ScheduleConflictError,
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
from core.services.channel import ChannelService
from core.services.game_session import GameSessionService
from core.services.trophy import TrophyService
from core.services.user import UserService
from core.utils.logger import log_game_event
from core.utils.scheduling import intervals_overlap
from core.utils.timezone import now_utc, parse_wall_clock_datetime

logger = logging.getLogger(__name__)

# GM/player trophy pair awarded (and revoked) per game type; game types with
# no entry here (e.g. special events) have no configured trophy.
_TROPHY_MAP_BY_GAME_TYPE = {
    "oneshot": (BADGE_OS_GM_ID, BADGE_OS_ID),
    "campaign": (BADGE_CAMPAIGN_GM_ID, BADGE_CAMPAIGN_ID),
}


class GameService:
    """Service layer for Game business logic.

    Handles game creation, updates, status transitions, player registration,
    and Discord integration. Owns transaction boundaries (commits).
    """

    def __init__(
        self,
        repository=None,
        user_service=None,
        channel_service=None,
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
        self.channel_service = channel_service or ChannelService()
        self.session_service = session_service or GameSessionService()
        self.trophy_service = trophy_service or TrophyService()
        self.discord = discord_service or DiscordService()
        self.settings_service = settings_service or SettingsService()
        self.viewer_repo = viewer_repository or GameViewerRepository()
        # State-pushing Discord calls go through the outbox (enqueued before
        # commit, executed by the scheduler); only publish() and the
        # user-composed messages still call Discord inline.
        self.outbox = outbox or DiscordOutboxService(discord_service=self.discord)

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

    def list_paginated(self, page: int = 1, per_page: int = 25, search: str | None = None):
        """List games (all statuses) paginated, for the admin panel.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            search: Optional term matched against game name and slug.

        Returns:
            Pagination result of Game instances ordered by date (newest first).
        """
        return self.repo.paginate(page=page, per_page=per_page, search=search)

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
        It mirrors the behaviour of the previous Flask-Admin model editor.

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
            game.update_from_dict(data)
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

    def get_by_slug_or_404(self, slug: str) -> Game:
        """Get game by slug or raise 404 (for Flask routes).

        Args:
            slug: URL-safe game identifier.

        Returns:
            Game instance.

        Raises:
            NotFound: Flask 404 error.
        """
        return self.repo.get_by_slug_or_404(slug)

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
        """Ensure a game's cover image URL, if set, is a well-formed http(s) URL.

        Args:
            url: URL to validate, or None/empty (always valid).

        Raises:
            ValidationError: If set but not an absolute http(s) URL.
        """
        if not url:
            return
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValidationError(
                "img must be an absolute http(s) URL.",
                field="img",
                details={"value": url},
            )

    def create(
        self,
        data: dict,
        gm_id: str,
        status: str = "draft",
        create_resources: bool = False,
    ) -> Game:
        """Create a new game.

        Args:
            data: Game data dictionary from form.
            gm_id: GM user ID.
            status: Initial status (draft, open, closed).
            create_resources: Whether to create Discord resources (role, channel).

        Returns:
            Created Game instance.

        Raises:
            ValidationError: If data is invalid.
            GamePostingBlockedError: If the GM is blocked from posting games.
            DiscordAPIError: If Discord resource creation fails.
        """
        from core.utils.form_parsers import (
            get_ambience,
            get_classification,
            parse_restriction_tags,
        )

        # Enforce the posting block before any DB work (and fetch GM name for slug).
        gm = self.user_service.get_by_id(gm_id)
        self._ensure_can_post_games(gm)

        try:
            # Parse special fields
            game_type, special_event_id = self.parse_game_type(data["type"])
            self._validate_img_url(data.get("img"))

            # Create game instance
            game = Game(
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
                restriction_tags=parse_restriction_tags(data),
                open_to_viewers="open_to_viewers" in data,
            )

            # Generate unique slug
            game.slug = self.generate_slug(data["name"], gm.slug_name)

            # Add to session
            self.repo.add(game)
            db.session.flush()  # Ensure game.id is available

            logger.info(f"Game object created: {game.name} with slug {game.slug}")

            # Create Discord resources if requested
            if create_resources:
                self._setup_game_resources(game)
                logger.info("Game post-creation setup completed.")

            db.session.commit()
            log_game_event(
                "create",
                game.id,
                f"Annonce créée avec le statut {game.status}.",
                user_id=game.gm_id,
            )
            logger.info(f"Game saved in DB with ID: {game.id}")

            self._invalidate_dashboard_stats(game.gm_id)
            return game

        except ValidationError:
            db.session.rollback()
            raise
        except Exception:
            db.session.rollback()
            logger.exception("Failed to create game")
            # Rollback Discord resources if they were created
            if create_resources and hasattr(game, "role"):
                self._rollback_discord_resources(game)
            raise

    def _setup_game_resources(self, game: Game) -> None:
        """Set up Discord resources for a game (role, channel, session, channel message).

        Args:
            game: Game instance.

        Raises:
            DiscordAPIError: If Discord operations fail.
        """
        # Create initial game session
        self.session_service.create(
            game,
            game.date,
            game.date + timedelta(hours=float(game.session_length)),
        )
        logger.info("Initial game session created.")

        # In direct-permission mode, skip role creation: players are granted channel
        # access via per-member permission overwrites instead of a dedicated role.
        direct_permissions = self.settings_service.is_direct_permissions_enabled()
        if direct_permissions:
            logger.info("Direct-permission mode: skipping role creation for game.")
        else:
            game.role = self.discord.create_role(
                name="PJ_" + game.slug,
                permissions=PLAYER_ROLE_PERMISSION,
                color=Game.COLORS[game.type],
            )["id"]
            logger.info(f"Role created with ID: {game.role}")

        # Create Discord channel (without a player-role overwrite in direct mode)
        category = self.channel_service.get_category(game.type)
        game.channel = self.discord.create_channel(
            name=game.slug.lower(),
            parent_id=category.id,
            role_id=game.role,
            gm_id=game.gm_id,
        )["id"]
        logger.info(f"Channel created with ID: {game.channel} under category: {category.id}")

        self.channel_service.increment_size(category)

        # Post and pin initial message in the game channel
        msg_id = self.discord.send_game_embed(game, embed_type="annonce_details")
        self.discord.pin_message(msg_id, game.channel)
        logger.info("Initial channel message posted and pinned.")

    def _rollback_discord_resources(self, game: Game) -> None:
        """Rollback Discord resources on error.

        Args:
            game: Game instance with potentially created resources.
        """
        if game.channel:
            self.discord.delete_channel(game.channel)
            logger.info(f"Channel {game.channel} deleted")
        if game.role:
            self.discord.delete_role(game.role)
            logger.info(f"Role {game.role} deleted")

    def update(self, slug: str, data: dict, user_id: str | None = None) -> Game:
        """Update an existing game.

        Args:
            slug: Game slug.
            data: Updated game data.
            user_id: ID of the user performing the update.

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If game doesn't exist.
            ValidationError: If data is invalid.
        """
        game = self.get_by_slug(slug)

        try:
            self._validate_img_url(data.get("img"))
            type_changed = self._apply_type_and_name(game, data)
            self._apply_updatable_fields(game, data)
            self._enqueue_announcement_refresh(game)
            if type_changed:
                self.outbox.enqueue("sync_game_type", {"game_id": game.id}, game_id=game.id)

            db.session.commit()
            log_game_event(
                "edit", game.id, "Le contenu de l'annonce a été édité.", user_id=user_id
            )
            logger.info(f"Game {game.id} changes saved")
            return game

        except ValidationError:
            db.session.rollback()
            raise
        except Exception:
            db.session.rollback()
            logger.exception(f"Failed to update game {game.id}")
            raise

    def _apply_type_and_name(self, game: Game, data: dict) -> bool:
        """Apply the requested type/name change, respecting draft-only restrictions.

        While a game is a draft, its type and name (and thus slug) may be freely
        edited. Once published, the name/slug are locked, but the game may still
        be switched between one-shot and campaign (a session growing beyond its
        planned scope, or a campaign trimmed down to a single session) — never
        into/out of a special event.

        Args:
            game: Game instance being updated (mutated in place).
            data: Submitted form data.

        Returns:
            True if the game's type changed post-publish, meaning its Discord
            channel/role need to be resynced.
        """
        if game.status == "draft":
            game_type, special_event_id = self.parse_game_type(data["type"])
            game.type = game_type
            game.special_event_id = special_event_id
            if data["name"] != game.name:
                gm = self.user_service.get_by_id(game.gm_id)
                game.slug = self.generate_slug(data["name"], gm.slug_name, exclude_slug=game.slug)
            game.name = data["name"]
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
        return False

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

    def _enqueue_announcement_refresh(self, game: Game) -> None:
        """Enqueue a refresh of the game's announcement embed, when it has one.

        Must be called before the commit carrying the change, so the refresh
        rides the same transaction.

        Args:
            game: Game whose announcement reflects the pending change.
        """
        if game.msg_id:
            self.outbox.enqueue_game_embed(game, "annonce")

    def publish(
        self,
        slug: str,
        silent: bool = False,
        user_id: str | None = None,
        allow_past_date: bool = False,
    ) -> Game:
        """Publish a draft game to Discord.

        Args:
            slug: Game slug.
            silent: If True, don't send announcement (set to closed instead of open).
            user_id: ID of the user performing the publish.
            allow_past_date: If True, publish even when the game's start date is in
                the past (its first session would be created in the past).

        Returns:
            Published Game instance.

        Raises:
            NotFoundError: If game doesn't exist.
            ValidationError: If game is already published or is full.
            GamePostingBlockedError: If the game's GM is blocked from posting.
            PastDateError: If the game's start date is in the past and
                ``allow_past_date`` is False.
            DiscordAPIError: If Discord operations fail.
        """
        game = self.get_by_slug(slug)

        self._ensure_can_post_games(game.gm)

        if game.msg_id:
            raise ValidationError("Game is already published.", field="status")

        if len(game.players) >= game.party_size:
            raise ValidationError("Cannot publish a full game.", field="party_size")

        # Resources may already exist from an earlier silent publish. In
        # direct-permission mode game.role stays None by design, so the channel
        # (always created by _setup_game_resources) is the only reliable marker
        # of whether setup has already run.
        resources_preexist = bool(game.channel)

        # A fresh setup creates the first session at game.date. Refuse to place it
        # in the past unless the caller has explicitly confirmed. Skip the check
        # when resources already exist (the session was created on the prior
        # silent publish, so nothing new is scheduled in the past here).
        if not resources_preexist and not allow_past_date and game.date < now_utc():
            raise PastDateError(
                "Game start date is in the past.",
                game_id=game.id,
            )

        created_channel = None
        created_role = None

        try:
            game.status = "closed" if silent else "open"

            # Set up resources if not already created
            if not resources_preexist:
                self._setup_game_resources(game)
                # Remember the freshly created IDs: db.session.rollback() in the
                # error path expires these attributes back to their (empty)
                # committed values, so we must capture them to undo the Discord
                # side-effects afterwards.
                created_channel = game.channel
                created_role = game.role

            # Send Discord announcement if not silent
            if not silent:
                game.msg_id = self.discord.send_game_embed(game, embed_type="annonce")
                logger.info(f"Discord embed sent with message ID: {game.msg_id}")

            db.session.commit()
            log_game_event(
                "edit",
                game.id,
                (
                    "L'annonce a été publiée et ouverte."
                    if not silent
                    else "L'annonce a été ouverte silencieusement."
                ),
                user_id=user_id,
            )
            logger.info(
                f"Game {game.id} published and {'opened' if not silent else 'opened silently'}."
            )

            return game

        except Exception:
            db.session.rollback()
            logger.exception(f"Failed to publish game {game.id}")
            # Only undo Discord resources created during THIS publish. Resources
            # from a prior silent publish must survive a failed re-publish —
            # deleting them here is what previously wiped users' game channels.
            if created_channel:
                self.discord.delete_channel(created_channel)
            if created_role:
                self.discord.delete_role(created_role)
            raise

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
        game = self.get_by_slug(slug)
        self._ensure_published(game, "close")
        if game.status == "closed":
            return game
        game.status = "closed"
        self._enqueue_announcement_refresh(game)

        db.session.commit()
        log_game_event(
            "edit", game.id, "L'annonce a été fermée aux inscriptions.", user_id=user_id
        )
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
        game = self.get_by_slug(slug)
        self._ensure_published(game, "reopen")
        if game.status == "open":
            return game
        game.status = "open"
        self._enqueue_announcement_refresh(game)

        db.session.commit()
        log_game_event(
            "edit", game.id, "L'annonce a été ouverte aux inscriptions.", user_id=user_id
        )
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
        game = self.get_by_slug(slug)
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
        self._enqueue_discord_cleanup(game)

        db.session.commit()
        log_game_event("edit", game.id, "L'annonce a été archivée.", user_id=user_id)
        logger.info(f"Game status for {game.id} has been updated to archived")

        # Award trophies
        msg = "Annonce archivée."
        if award_trophies:
            if self._award_game_trophies(game):
                game.trophies_awarded = True
                db.session.commit()
                msg += " Badges distribués."
            else:
                msg += " Échec de la distribution de certains badges."
        else:
            msg += " Badges non-distribués."

        log_game_event("delete", game.id, msg, user_id=user_id)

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
        db.session.commit()

        log_game_event("edit", game.id, "Badges distribués manuellement.", user_id=user_id)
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
        db.session.commit()

        log_game_event("edit", game.id, "Badges retirés manuellement.", user_id=user_id)
        logger.info(f"Trophies manually revoked for game {game.id}")

        self._invalidate_dashboard_stats(game.gm_id, *(p.id for p in game.players))
        return game

    def _revoke_game_trophies(self, game: Game) -> None:
        """Revoke trophies from GM and players.

        Missing associations (e.g. a player who never actually received the
        trophy because ``_award_game_trophies`` failed for them) are skipped
        rather than aborting the rest of the revocation.

        Args:
            game: Game instance.
        """
        for user_id, trophy_id in self._trophy_recipients(game):
            try:
                self.trophy_service.decrement_user_trophy(user_id=user_id, trophy_id=trophy_id)
            except NotFoundError:
                logger.debug(f"User {user_id} had no trophy {trophy_id} to revoke")
            except Exception:
                logger.exception(f"Failed to revoke trophies for game {game.id}")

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

        Args:
            game: Locked game instance.
        """
        if len(game.players) < game.party_size or game.party_selection:
            return

        game.status = "closed"
        self._enqueue_announcement_refresh(game)
        log_game_event(
            "edit",
            game.id,
            "Annonce fermée automatiquement après avoir atteint le nombre "
            f"max de joueur·euses ({game.party_size}).",
        )
        logger.info(f"Game status for {game.id} has been updated to closed")

    def _auto_reopen_if_space(self, game: Game) -> bool:
        """Reopen a game that was auto-closed once a seat frees up.

        Mirror of :meth:`_auto_close_if_full`. Party-selection games are never
        reopened automatically (the GM curates the roster).

        Args:
            game: Game instance a player was just removed from.

        Returns:
            True if the game was reopened, False otherwise.
        """
        if game.status != "closed" or len(game.players) >= game.party_size or game.party_selection:
            return False

        game.status = "open"
        log_game_event(
            "edit",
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

        Raises:
            DuplicateRegistrationError: If the user is already registered.
            GameFullError: If the game is at capacity and force is False.
            GameClosedError: If the game is closed and force is False.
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

        if game.status == "closed" and not force:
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

    def _log_registration_event(self, game: Game, user: User, force: bool) -> None:
        """Log a registration event, distinguishing self-registration from a GM add.

        Args:
            game: Game the user was registered to.
            user: User that was registered.
            force: If True, the player was added by the GM.
        """
        msg = (
            "Le·a joueur·euse a été ajouté·e à la partie par le MJ."
            if force
            else "Le·a joueur·euse s'est inscrit·e sur l'annonce."
        )
        log_game_event("register", game.id, msg, user_id=user.id)

    def delete(self, slug: str) -> None:
        """Delete a game permanently.

        Args:
            slug: Game slug.

        Raises:
            NotFoundError: If game doesn't exist.
        """
        game = self.get_by_slug(slug)
        affected = [game.gm_id, *(p.id for p in game.players)]
        self.repo.delete_by_id(game.id)
        db.session.commit()
        logger.info(f"Game {game.id} has been deleted.")
        self._invalidate_dashboard_stats(*affected)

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

            locked_game.players.append(user)
            self._auto_close_if_full(locked_game)
            self.outbox.enqueue_grant_access(locked_game, user.id)
            self.outbox.enqueue_game_embed(locked_game, "register", player=user.id)

            # A player is a stronger relationship than a spectator follow —
            # drop any lingering viewer follow so the user isn't tracked as
            # both at once (mirrors the symmetric guard in ``follow()``).
            viewer = self.viewer_repo.get(locked_game.id, user.id)
            if viewer is not None:
                self.viewer_repo.delete(viewer)

            db.session.commit()

            self._log_registration_event(locked_game, user, force)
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
        game = self.get_by_slug(slug)
        user = self.user_service.get_by_id(user_id)

        if user not in game.players:
            raise ValidationError(
                "User is not registered for this game.",
                field="user_id",
                code="NOT_REGISTERED",
            )

        game.players.remove(user)
        if self._auto_reopen_if_space(game):
            # Title and register button of the announcement reflect the status.
            self._enqueue_announcement_refresh(game)
        self.outbox.enqueue_revoke_access(game, user.id)

        db.session.commit()
        logger.info(f"User {user.id} removed from Game {game.id}")

        log_game_event(
            "unregister",
            game.id,
            "Le·a joueur·euse a été désinscrit·e de l'annonce.",
            user_id=user.id,
        )

        self._invalidate_dashboard_stats(user.id, game.gm_id)
        return game

    def register_self(self, slug: str, user_id: str) -> Game:
        """Register the caller to a game (a player signing up on their own).

        The rules of a self-registration, shared by the website and the API:
        only a published, not archived game; never its own GM; capacity and
        status are bypassed when the GM picks the players (``party_selection``);
        the schedule-conflict check always applies.

        Args:
            slug: Game slug.
            user_id: The registering user.

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If the game or user doesn't exist.
            ValidationError: Code ``GM_CANNOT_REGISTER`` for the game's own GM.
            GameClosedError: If the game is a draft or archived, or closed (unless
                ``party_selection``).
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
        return self.register_player(slug, user_id, force=game.party_selection)

    def add_player(self, slug: str, user_id: str) -> Game:
        """Add a member to a game on behalf of its GM or an admin (trusted add).

        The caller's authorization (GM of the game, or admin) is checked by the
        presentation layer. Capacity, status and schedule checks are bypassed;
        the member must hold the Discord player role. Unknown Discord ids get a
        user row on the fly.

        Args:
            slug: Game slug.
            user_id: Discord id of the member to add.

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If the game doesn't exist.
            ValidationError: Code ``GAME_ARCHIVED``, ``GM_CANNOT_REGISTER`` (the
                game's own GM) or ``NOT_A_PLAYER`` (no Discord player role).
            DuplicateRegistrationError: If the member is already registered.
        """
        game = self.get_by_slug(slug)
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

    def remove_player(self, slug: str, user_id: str) -> Game:
        """Remove a player from a game (self-unregistration or a GM/admin removal).

        Args:
            slug: Game slug.
            user_id: The player to remove.

        Returns:
            Updated Game instance.

        Raises:
            NotFoundError: If the game or user doesn't exist.
            ValidationError: Code ``GAME_ARCHIVED`` (the roster of an archived game
                is final), or if the user is not registered.
        """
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
            ValidationError: If the message is empty, the game has no channel, or the
                message (with mentions added) exceeds Discord's length limit.
            DiscordAPIError: If the Discord request fails.
        """
        from core.utils.game_embeds import build_notify_content

        game = self.get_by_slug(slug)

        cleaned = (message or "").strip()
        if not cleaned:
            raise ValidationError("Notification message is required.", field="message")
        if not game.channel:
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

        self.discord.send_message(
            content,
            game.channel,
            allowed_mentions={"parse": ["users", "roles"]},
        )
        logger.info(f"Notification posted in channel {game.channel} for game {game.id}")
        log_game_event(
            "edit",
            game.id,
            "Le MJ a notifié les joueur·euses dans le salon.",
            user_id=user_id,
        )

        return game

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

    def is_viewer(self, game: Game, user_id: str) -> bool:
        """Check if a user follows a game as a viewer (spectator).

        Args:
            game: Game instance.
            user_id: User ID to check.

        Returns:
            True if the user currently follows this game as a viewer.
        """
        return self.viewer_repo.get(game.id, user_id) is not None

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
            filters: Search filters dict.
            page: Page number.
            per_page: Items per page.
            user_payload: User auth payload.

        Returns:
            Pagination of matching games.
        """
        return self.repo.search(filters, page, per_page, user_payload)
