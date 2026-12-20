"""Tests for GameService."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch

import pytest
from sqlalchemy import text

from config.constants import (
    BADGE_OS_GM_ID,
    DISCORD_NAME_MAX,
    MAX_SLUG_LENGTH,
    PLAYER_ROLE_PERMISSION,
    TODO_REPORT_STEP,
)
from core.exceptions import (
    DuplicateRegistrationError,
    GameClosedError,
    GameFullError,
    GameNotBranchableError,
    GamePostingBlockedError,
    NotFoundError,
    PastDateError,
    ScheduleConflictError,
    SessionConflictError,
    TrophiesAlreadyAwardedError,
    TrophiesNotAwardedError,
    TrophyAwardFailedError,
    ValidationError,
)
from core.models import DiscordTask, Game, GameEvent, Todo
from core.models.trophy import UserTrophy
from core.services.game import AlertDetails, GameService
from core.utils.game_embeds import EmbedDetails
from core.utils.timezone import format_human, now_utc
from tests.factories import (
    GameFactory,
    GameSessionFactory,
    SpecialEventFactory,
    UserFactory,
)


class TestGameService:
    def test_get_by_id(self, db_session, sample_game, game_service):
        game = game_service.get_by_id(sample_game.id)
        assert game is not None
        assert game.id == sample_game.id

    def test_get_by_id_not_found(self, db_session, game_service):
        with pytest.raises(NotFoundError):
            game_service.get_by_id(999999)

    def test_get_by_slug(self, db_session, sample_game, game_service):
        game = game_service.get_by_slug(sample_game.slug)
        assert game is not None
        assert game.slug == sample_game.slug

    def test_get_by_slug_not_found(self, db_session, game_service):
        with pytest.raises(NotFoundError):
            game_service.get_by_slug("nonexistent")

    def test_generate_slug(self, db_session, game_service):
        slug = game_service.generate_slug("My Game", "TestGM")
        assert slug == "my-game-par-testgm"

    def test_generate_slug_with_collision(
        self, db_session, admin_user, default_system, game_service
    ):
        base_slug = "collision-test-par-testgm"
        GameFactory(
            db_session,
            slug=base_slug,
            name="Collision Test",
            gm_id=admin_user.id,
            system_id=default_system.id,
        )

        slug = game_service.generate_slug("Collision Test", "TestGM")
        assert slug != base_slug

    def test_generate_slug_exclude_does_not_produce_false_collision(
        self, db_session, admin_user, default_system, game_service
    ):
        """Excluding the current slug should not cause a rename to itself to produce slug-2."""
        existing_slug = "my-game-par-testgm"
        GameFactory(
            db_session,
            slug=existing_slug,
            name="My Game",
            gm_id=admin_user.id,
            system_id=default_system.id,
        )

        slug = game_service.generate_slug("My Game", "TestGM", exclude_slug=existing_slug)
        assert slug == existing_slug

    def test_generate_slug_exclude_does_not_bypass_real_collision(
        self, db_session, admin_user, default_system, game_service
    ):
        """Excluding the current slug must not hide collisions with other games."""
        other_slug = "plop-par-testgm"
        current_slug = "test-par-testgm"
        GameFactory(
            db_session,
            slug=other_slug,
            name="Plop",
            gm_id=admin_user.id,
            system_id=default_system.id,
        )
        GameFactory(
            db_session,
            slug=current_slug,
            name="Test",
            gm_id=admin_user.id,
            system_id=default_system.id,
        )

        slug = game_service.generate_slug("Plop", "TestGM", exclude_slug=current_slug)
        assert slug != other_slug

    def test_generate_slug_caps_long_name(self, db_session, game_service):
        """A very long name must yield a slug short enough for Discord names.

        Discord caps role ("PJ_<slug>") and channel names at 100 chars; the slug
        itself is bounded so those derived names never exceed the limit.
        """
        long_name = "Lorem ipsum dolor sit amet " * 10  # ~270 chars

        slug = game_service.generate_slug(long_name, "TestGM")

        assert len(slug) <= MAX_SLUG_LENGTH
        assert len("PJ_" + slug) <= DISCORD_NAME_MAX

    def test_parse_game_type_oneshot(self, db_session, game_service):
        game_type, event_id = game_service.parse_game_type("oneshot")
        assert game_type == "oneshot"
        assert event_id is None

    def test_parse_game_type_special_event(self, db_session, game_service):
        game_type, event_id = game_service.parse_game_type("specialevent-1000")
        assert game_type == "oneshot"
        assert event_id == 1000

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_create_draft_game(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        admin_user,
        default_system,
        game_service,
    ):
        mock_class.return_value = {
            "action": 1,
            "investigation": 1,
            "interaction": 0,
            "horror": 0,
        }
        mock_ambience.return_value = ["serious"]
        mock_tags.return_value = None

        data = {
            "name": "New Draft Game",
            "type": "oneshot",
            "length": "4h",
            "system": default_system.id,
            "vtt": None,
            "description": "Test game",
            "restriction": "all",
            "party_size": 5,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "session_length": 4.0,
            "characters": "self",
        }

        game = game_service.create(data, admin_user.id, status="draft")

        assert game is not None
        assert game.slug == f"new-draft-game-par-{admin_user.username}"
        assert game.status == "draft"
        assert game.name == "New Draft Game"
        assert game.party_size == 5
        assert game.open_to_viewers is False

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_create_sets_open_to_viewers_from_checkbox_presence(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        admin_user,
        default_system,
        game_service,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None

        data = {
            "name": "Spectator Friendly Game",
            "type": "oneshot",
            "length": "4h",
            "system": default_system.id,
            "description": "Test game",
            "restriction": "all",
            "party_size": 5,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "session_length": 4.0,
            "characters": "self",
            "open_to_viewers": "on",  # HTML checkbox: presence means checked
        }

        game = game_service.create(data, admin_user.id, status="draft")

        assert game.open_to_viewers is True

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_create_blocked_gm_raises(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        admin_user,
        default_system,
        game_service,
    ):
        """A GM flagged as blocked cannot create a game."""
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None

        admin_user.can_post_games = False
        db_session.flush()

        data = {
            "name": "Blocked Game",
            "type": "oneshot",
            "length": "4h",
            "system": default_system.id,
            "description": "Test",
            "restriction": "all",
            "party_size": 4,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "session_length": 4.0,
            "characters": "self",
        }

        with pytest.raises(GamePostingBlockedError):
            game_service.create(data, admin_user.id)

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_create_rejects_malformed_img_url(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        admin_user,
        default_system,
        game_service,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None

        data = {
            "name": "Bad Img Game",
            "type": "oneshot",
            "length": "4h",
            "system": default_system.id,
            "description": "Test",
            "restriction": "all",
            "party_size": 4,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "session_length": 4.0,
            "characters": "self",
            "img": "not-a-url",
        }

        with pytest.raises(ValidationError) as exc_info:
            game_service.create(data, admin_user.id)
        assert exc_info.value.field == "img"

    @pytest.mark.parametrize(
        "url", ["http://i.imgur.com/a.png", "javascript:alert(1)", "https://"]
    )
    def test_cover_image_over_https_only(self, url):
        """Every visitor loads the cover: never over plain http."""
        with pytest.raises(ValidationError) as exc_info:
            GameService._validate_img_url(url)
        assert exc_info.value.field == "img"
        GameService._validate_img_url("https://i.imgur.com/a.webp")

    def test_publish_blocked_gm_raises(self, db_session, admin_user, default_system, game_service):
        """Publishing is blocked when the game's GM has been flagged."""
        game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            status="draft",
        )
        admin_user.can_post_games = False
        db_session.flush()

        with pytest.raises(GamePostingBlockedError):
            game_service.publish(game.slug)

    def test_publishing_needs_the_gms_rules_accepted(
        self, db_session, admin_user, default_system, game_service, published_rules
    ):
        """Once the GMs' rules are published, the game's GM accepts them before publishing."""
        published_rules.create("gm", {"title": "Préparer", "body_md": "Préparez."})
        published_rules.publish("gm", None)
        game = GameFactory(
            db_session, gm_id=admin_user.id, system_id=default_system.id, status="draft"
        )

        with pytest.raises(ValidationError) as caught:
            game_service.publish(game.slug)
        assert caught.value.code == "GM_RULES_NOT_ACCEPTED"

        published_rules.accept(admin_user.id, "gm")
        assert game_service.publish(game.slug, allow_past_date=True).status == "open"

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_update_game(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        sample_game,
        default_system,
        game_service,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None

        data = {
            "name": "Test Service Game",
            "type": "oneshot",
            "system": default_system.id,
            "description": "Updated description",
            "restriction": "16+",
            "party_size": 6,
            "xp": "seasoned",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "length": "4h",
            "session_length": 4.0,
            "characters": "pregen",
        }

        game = game_service.update(sample_game.slug, data)

        assert game.description == "Updated description"
        assert game.restriction == "16+"
        assert game.party_size == 6
        assert game.open_to_viewers is False

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_update_rejects_malformed_img_url(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        sample_game,
        default_system,
        game_service,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None

        data = {
            "name": sample_game.name,
            "type": "oneshot",
            "system": default_system.id,
            "description": "Updated description",
            "restriction": "all",
            "party_size": 4,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "length": "4h",
            "session_length": 4.0,
            "characters": "self",
            "img": "javascript:alert(1)",
        }

        with pytest.raises(ValidationError) as exc_info:
            game_service.update(sample_game.slug, data)
        assert exc_info.value.field == "img"

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_update_sets_open_to_viewers_from_checkbox_presence(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        sample_game,
        default_system,
        game_service,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None
        sample_game.open_to_viewers = True
        db_session.commit()

        data = {
            "name": sample_game.name,
            "type": "oneshot",
            "system": default_system.id,
            "description": "Updated description",
            "restriction": "all",
            "party_size": 4,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "length": "4h",
            "session_length": 4.0,
            "characters": "self",
            # No "open_to_viewers" key: unchecked checkboxes are absent from
            # form data, so the field must be cleared on save.
        }

        game = game_service.update(sample_game.slug, data)

        assert game.open_to_viewers is False

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_update_draft_game_regenerates_slug_on_rename(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        sample_game,
        default_system,
        game_service,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None
        old_slug = sample_game.slug

        data = {
            "name": "Renamed Game",
            "type": "oneshot",
            "system": default_system.id,
            "description": "desc",
            "restriction": "all",
            "party_size": 4,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "length": "3h",
            "session_length": 3.0,
            "characters": "self",
        }

        game = game_service.update(old_slug, data)

        assert game.name == "Renamed Game"
        assert game.slug != old_slug
        assert "renamed-game" in game.slug

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_update_draft_game_slug_unchanged_when_name_unchanged(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        sample_game,
        default_system,
        game_service,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None
        old_slug = sample_game.slug

        data = {
            "name": sample_game.name,
            "type": "oneshot",
            "system": default_system.id,
            "description": "Updated description",
            "restriction": "all",
            "party_size": 4,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "length": "3h",
            "session_length": 3.0,
            "characters": "self",
        }

        game = game_service.update(old_slug, data)

        assert game.slug == old_slug

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_rename_published_game_renames_slug_role_and_channel(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        sample_game,
        default_system,
        game_service,
        mock_discord,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None
        sample_game.status = "open"
        sample_game.msg_id = "existing_msg"
        db_session.commit()
        sample_game.role = "role_1"
        sample_game.channel = "chan_1"
        sample_game.slug = game_service.generate_slug(sample_game.name, sample_game.gm.slug_name)
        db_session.commit()
        old_slug = sample_game.slug

        data = {
            "name": "Un Nouveau Nom",
            "type": "oneshot",
            "system": default_system.id,
            "description": "Updated description",
            "restriction": "all",
            "party_size": 4,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "length": "3h",
            "session_length": 3.0,
            "characters": "self",
        }

        game = game_service.update(old_slug, data)

        new_slug = game.slug
        assert game.name == "Un Nouveau Nom"
        assert new_slug.startswith("un-nouveau-nom-par-")
        game_service.outbox.drain()
        mock_discord.rename_role.assert_called_once_with("role_1", f"PJ_{new_slug}")
        mock_discord.rename_channel.assert_called_once_with("chan_1", new_slug)
        mock_discord.update_game_details.assert_called_once_with(game)

        # The announcement is edited: its title and its link button follow.
        (edited,) = mock_discord.send_game_embed.call_args_list
        assert edited.args[0].slug == new_slug
        assert edited.kwargs["embed_type"] == "annonce"
        with pytest.raises(NotFoundError):
            game_service.get_by_slug(old_slug)

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_update_published_oneshot_can_upgrade_to_campaign(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        sample_game,
        default_system,
        game_service,
        mock_discord,
        oneshot_channel,
        campaign_channel,
        isolated_channel_categories,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None
        sample_game.status = "open"
        sample_game.role = "role_123"
        sample_game.channel = oneshot_channel.id
        db_session.commit()

        data = {
            "name": sample_game.name,
            "type": "campaign",
            "system": default_system.id,
            "description": "desc",
            "restriction": "all",
            "party_size": 4,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "length": "3h",
            "session_length": 3.0,
            "characters": "self",
        }

        game = game_service.update(sample_game.slug, data)
        game_service.outbox.drain()

        assert game.type == "campaign"
        mock_discord.update_channel_parent.assert_called_once_with(
            oneshot_channel.id, campaign_channel.id
        )
        mock_discord.update_role_color.assert_called_once_with("role_123", Game.COLORS["campaign"])

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_update_published_campaign_can_downgrade_to_oneshot(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        sample_game,
        default_system,
        game_service,
        mock_discord,
        oneshot_channel,
        campaign_channel,
        isolated_channel_categories,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None
        sample_game.type = "campaign"
        sample_game.status = "open"
        sample_game.role = "role_456"
        sample_game.channel = campaign_channel.id
        db_session.commit()

        data = {
            "name": sample_game.name,
            "type": "oneshot",
            "system": default_system.id,
            "description": "desc",
            "restriction": "all",
            "party_size": 4,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "length": "3h",
            "session_length": 3.0,
            "characters": "self",
        }

        game = game_service.update(sample_game.slug, data)
        game_service.outbox.drain()

        assert game.type == "oneshot"
        mock_discord.update_channel_parent.assert_called_once_with(
            campaign_channel.id, oneshot_channel.id
        )
        mock_discord.update_role_color.assert_called_once_with("role_456", Game.COLORS["oneshot"])

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_update_published_game_type_unchanged_skips_move_and_recolor(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        sample_game,
        default_system,
        game_service,
        mock_discord,
        oneshot_channel,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None
        sample_game.status = "open"
        sample_game.role = "role_123"
        sample_game.channel = oneshot_channel.id
        db_session.commit()

        data = {
            "name": sample_game.name,
            "type": "oneshot",
            "system": default_system.id,
            "description": "desc",
            "restriction": "all",
            "party_size": 4,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "length": "3h",
            "session_length": 3.0,
            "characters": "self",
        }

        game = game_service.update(sample_game.slug, data)
        game_service.outbox.drain()

        assert game.type == "oneshot"
        mock_discord.update_channel_parent.assert_not_called()
        mock_discord.update_role_color.assert_not_called()

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_update_published_special_event_game_type_stays_locked(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        sample_game,
        default_system,
        game_service,
        mock_discord,
        admin_user,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None
        event = SpecialEventFactory(db_session)
        sample_game.status = "open"
        sample_game.special_event_id = event.id
        db_session.commit()

        data = {
            "name": sample_game.name,
            "type": "campaign",
            "system": default_system.id,
            "description": "desc",
            "restriction": "all",
            "party_size": 4,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "length": "3h",
            "session_length": 3.0,
            "characters": "self",
        }

        with pytest.raises(ValidationError) as refused:
            game_service.update(sample_game.slug, data)
        game_service.outbox.drain()

        assert refused.value.code == "TYPE_LOCKED"
        game = sample_game
        assert game.type == "oneshot"
        assert game.special_event_id == event.id
        mock_discord.update_channel_parent.assert_not_called()
        mock_discord.update_role_color.assert_not_called()

    @patch("core.utils.form_parsers.get_classification")
    @patch("core.utils.form_parsers.get_ambience")
    @patch("core.utils.form_parsers.parse_restriction_tags")
    def test_update_published_type_change_without_role_skips_recolor(
        self,
        mock_tags,
        mock_ambience,
        mock_class,
        db_session,
        sample_game,
        default_system,
        game_service,
        mock_discord,
        oneshot_channel,
        campaign_channel,
    ):
        mock_class.return_value = {}
        mock_ambience.return_value = []
        mock_tags.return_value = None
        sample_game.status = "open"
        sample_game.role = None
        sample_game.channel = oneshot_channel.id
        db_session.commit()

        data = {
            "name": sample_game.name,
            "type": "campaign",
            "system": default_system.id,
            "description": "desc",
            "restriction": "all",
            "party_size": 4,
            "xp": "all",
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "length": "3h",
            "session_length": 3.0,
            "characters": "self",
        }

        game = game_service.update(sample_game.slug, data)
        game_service.outbox.drain()

        assert game.type == "campaign"
        mock_discord.update_channel_parent.assert_called_once()
        mock_discord.update_role_color.assert_not_called()

    def test_publish_game(
        self, db_session, sample_game, mock_discord, game_service, oneshot_channel
    ):
        mock_discord.send_game_embed.return_value = "msg_123456"

        game = game_service.publish(sample_game.slug, silent=False, allow_past_date=True)

        # The transition and first session commit at once; Discord follows on drain.
        assert game.status == "open"
        assert len(game.sessions) == 1
        assert game.channel is None
        assert game.msg_id is None
        assert game_service.discord_sync(game) == "pending"
        mock_discord.create_channel.assert_not_called()

        game_service.outbox.drain()

        assert game.role == "mock_role_id"
        assert game.channel == "mock_channel_id"
        assert game.msg_id == "msg_123456"
        assert game_service.discord_sync(game) == "done"
        embed_types = [c.kwargs["embed_type"] for c in mock_discord.send_game_embed.call_args_list]
        assert embed_types == ["annonce_details", "annonce"]
        mock_discord.pin_message.assert_called_once_with("msg_123456", "mock_channel_id")

    def test_publish_game_silent(
        self, db_session, sample_game, mock_discord, game_service, oneshot_channel
    ):
        game = game_service.publish(sample_game.slug, silent=True, allow_past_date=True)
        game_service.outbox.drain()

        assert game.status == "closed"
        assert game.channel == "mock_channel_id"
        assert game.msg_id is None
        mock_discord.send_game_embed.assert_called_once_with(game, embed_type="annonce_details")

    def test_publish_already_published(self, db_session, sample_game, game_service):
        sample_game.msg_id = "existing_msg"
        db_session.commit()

        with pytest.raises(ValidationError, match="already published"):
            game_service.publish(sample_game.slug)

    def test_publish_past_date_raises(
        self, db_session, sample_game, mock_discord, game_service, oneshot_channel
    ):
        """Publishing a draft dated in the past must be refused without confirmation."""
        sample_game.date = datetime.now() - timedelta(days=1)
        db_session.commit()

        with pytest.raises(PastDateError):
            game_service.publish(sample_game.slug)

        # No resources or announcement should have been created.
        assert sample_game.status == "draft"
        assert sample_game.channel is None
        mock_discord.create_channel.assert_not_called()

    def test_publish_past_date_allowed(
        self, db_session, sample_game, mock_discord, game_service, oneshot_channel
    ):
        """With explicit confirmation, a past-dated draft publishes normally."""
        sample_game.date = datetime.now() - timedelta(days=1)
        db_session.commit()
        mock_discord.send_game_embed.return_value = "msg_past"

        game = game_service.publish(sample_game.slug, silent=False, allow_past_date=True)
        game_service.outbox.drain()

        assert game.status == "open"
        assert game.msg_id == "msg_past"

    def test_publish_future_date_ok(
        self, db_session, sample_game, mock_discord, game_service, oneshot_channel
    ):
        """A future start date needs no confirmation to publish."""
        sample_game.date = datetime.now() + timedelta(days=7)
        db_session.commit()
        mock_discord.send_game_embed.return_value = "msg_future"

        game = game_service.publish(sample_game.slug, silent=False)
        game_service.outbox.drain()

        assert game.status == "open"
        assert game.msg_id == "msg_future"

    def test_publish_near_now_date_judged_consistently(
        self, db_session, sample_game, mock_discord, game_service, oneshot_channel
    ):
        """A date a few minutes away from "now" is judged correctly either way.

        Regression test: "now" used to be computed three different ways
        across the codebase (naive container-local, aware UTC, Europe/Paris
        wall time), which could disagree by 1-2h depending on DST. A 5-minute
        margin is far smaller than that discrepancy, so a reintroduced
        naive/aware mix would flip the verdict and fail this test — a
        days-wide margin (see the two tests above) would not catch that
        class of bug.
        """
        sample_game.date = now_utc() - timedelta(minutes=5)
        db_session.commit()

        with pytest.raises(PastDateError):
            game_service.publish(sample_game.slug)
        assert sample_game.status == "draft"
        assert sample_game.channel is None

        sample_game.date = now_utc() + timedelta(minutes=5)
        db_session.commit()
        mock_discord.send_game_embed.return_value = "msg_boundary"

        game = game_service.publish(sample_game.slug, silent=False)

        assert game.status == "open"

    def test_close_game(self, db_session, sample_game, game_service):
        sample_game.status = "open"
        db_session.commit()

        game = game_service.close(sample_game.slug)

        assert game.status == "closed"

    def test_reopen_game(self, db_session, sample_game, game_service):
        sample_game.status = "closed"
        db_session.commit()

        game = game_service.reopen(sample_game.slug)

        assert game.status == "open"

    def test_archive_game(self, db_session, sample_game, mock_discord, game_service):
        sample_game.status = "closed"
        sample_game.role = "role_123"
        sample_game.channel = "channel_456"
        db_session.commit()

        game_service.archive(sample_game.slug, award_trophies=False)

        game = game_service.get_by_slug(sample_game.slug)
        assert game.status == "archived"
        assert game.trophies_awarded is False
        mock_discord.delete_channel.assert_not_called()  # not before the drain

        game_service.outbox.drain()

        mock_discord.delete_channel.assert_called_once_with("channel_456")
        mock_discord.delete_role.assert_called_once_with("role_123")

    def test_archive_game_persists_trophies_awarded(
        self, db_session, sample_game, mock_discord, game_service
    ):
        """The award_trophies decision is persisted on the game row.

        Downstream aggregates (e.g. the special-event leaderboard) rely on
        this column to know which archived games actually handed out trophies.
        """
        sample_game.status = "closed"
        db_session.commit()
        GameSessionFactory(db_session, game_id=sample_game.id)

        game_service.archive(sample_game.slug, award_trophies=True)

        game = game_service.get_by_slug(sample_game.slug)
        assert game.trophies_awarded is True

    def test_archive_game_award_failure_does_not_persist_trophies_awarded(
        self, db_session, sample_game, mock_discord
    ):
        """A trophy-award failure must not leave trophies_awarded=True lying about it.

        Previously the flag was committed before trophy awarding even ran, so
        a mid-award failure (or one recipient erroring) still left the game
        marked as awarded.
        """
        mock_trophy_service = Mock()
        mock_trophy_service.award.side_effect = Exception("Trophy DB error")
        service = GameService(discord_service=mock_discord, trophy_service=mock_trophy_service)

        sample_game.status = "closed"
        sample_game.type = "oneshot"
        db_session.commit()
        GameSessionFactory(db_session, game_id=sample_game.id)

        service.archive(sample_game.slug, award_trophies=True)

        game = service.get_by_slug(sample_game.slug)
        assert game.status == "archived"
        assert game.trophies_awarded is False

    def test_archive_open_game_without_channel_still_honors_award_trophies(
        self, db_session, sample_game, mock_discord, game_service
    ):
        """A published (non-draft) game is trusted even without a Discord channel.

        `admin_update()` can promote a game straight to "open" without going
        through `publish()` (e.g. onboarding a pre-existing game), so a
        missing channel alone must not be treated as "never played".
        """
        sample_game.status = "open"
        assert sample_game.channel is None
        db_session.commit()
        GameSessionFactory(db_session, game_id=sample_game.id)

        game_service.archive(sample_game.slug, award_trophies=True)

        game = game_service.get_by_slug(sample_game.slug)
        assert game.trophies_awarded is True

    def test_archive_game_without_sessions_ignores_award_trophies(
        self, db_session, sample_game, mock_discord, game_service
    ):
        """A published game that never had a single session isn't "actually run".

        Covers a game cancelled before its first session, or archived right
        after publishing: trophies must not be awarded even if requested,
        mirroring the draft guard above.
        """
        sample_game.status = "closed"
        assert sample_game.sessions == []
        db_session.commit()

        game_service.archive(sample_game.slug, award_trophies=True)

        game = game_service.get_by_slug(sample_game.slug)
        assert game.status == "archived"
        assert game.trophies_awarded is False

    def test_archive_draft_game_ignores_award_trophies(
        self, db_session, sample_game, mock_discord, game_service
    ):
        """A draft never left planning/review, so it can't have been played.

        Even if the caller asks for trophies (e.g. an admin force-added a
        player to the draft, or a tampered form submission — the UI hides
        this toggle for drafts), archiving it must not honor award_trophies.
        """
        sample_game.status = "draft"
        db_session.commit()

        game_service.archive(sample_game.slug, award_trophies=True)

        game = game_service.get_by_slug(sample_game.slug)
        assert game.status == "archived"
        assert game.trophies_awarded is False

    def test_archive_game_already_archived_is_noop(
        self, db_session, sample_game, mock_discord, game_service
    ):
        sample_game.status = "archived"
        db_session.commit()

        # Should not raise and should not touch Discord resources
        game_service.archive(sample_game.slug, award_trophies=True)

        mock_discord.delete_role.assert_not_called()
        mock_discord.delete_channel.assert_not_called()
        # Idempotency guard returns before any field is touched.
        assert sample_game.trophies_awarded is False

    def test_award_trophies_manually(self, db_session, sample_game, admin_user, game_service):
        """An admin can award trophies for an archived game that opted out."""
        sample_game.status = "archived"
        sample_game.type = "oneshot"
        sample_game.trophies_awarded = False
        db_session.commit()

        game = game_service.award_trophies(sample_game.id, user_id=admin_user.id)

        assert game.trophies_awarded is True
        event = (
            db_session.query(GameEvent)
            .filter_by(game_id=sample_game.id, action="edit")
            .order_by(GameEvent.id.desc())
            .first()
        )
        assert event is not None
        assert "manuellement" in event.description
        assert event.user_id == admin_user.id

    def test_award_trophies_not_archived_raises(self, db_session, sample_game, game_service):
        """Trophies can't be manually awarded before the game is archived."""
        sample_game.status = "open"
        db_session.commit()

        with pytest.raises(ValidationError):
            game_service.award_trophies(sample_game.id)

        assert sample_game.trophies_awarded is False

    def test_award_trophies_already_awarded_raises(self, db_session, sample_game, game_service):
        """Calling it twice (or after archive() already awarded) is rejected."""
        sample_game.status = "archived"
        sample_game.trophies_awarded = True
        db_session.commit()

        with pytest.raises(TrophiesAlreadyAwardedError):
            game_service.award_trophies(sample_game.id)

    def test_award_trophies_not_found_raises(self, db_session, game_service):
        with pytest.raises(NotFoundError):
            game_service.award_trophies(999999)

    def test_award_trophies_failure_raises_and_does_not_persist(self, db_session, sample_game):
        """A failed award raises instead of silently marking the game as awarded."""
        mock_trophy_service = Mock()
        mock_trophy_service.award.side_effect = Exception("Trophy DB error")
        service = GameService(trophy_service=mock_trophy_service)

        sample_game.status = "archived"
        sample_game.type = "oneshot"
        sample_game.trophies_awarded = False
        db_session.commit()

        with pytest.raises(TrophyAwardFailedError):
            service.award_trophies(sample_game.id)

        assert sample_game.trophies_awarded is False

    def test_revoke_trophies_manually(self, db_session, sample_game, admin_user, game_service):
        """An admin can undo trophies awarded (manually or at archive time).

        Quantity deltas (not absolute counts) are asserted since ``admin_user``
        is a real, shared seeded user who may already hold this non-unique
        "games GM'd" trophy from unrelated data.
        """
        sample_game.status = "archived"
        sample_game.type = "oneshot"
        sample_game.trophies_awarded = False
        db_session.commit()

        def gm_trophy_quantity():
            user_trophy = db_session.get(UserTrophy, (admin_user.id, BADGE_OS_GM_ID))
            return user_trophy.quantity if user_trophy else 0

        baseline = gm_trophy_quantity()
        game_service.award_trophies(sample_game.id)
        assert gm_trophy_quantity() == baseline + 1

        game = game_service.revoke_trophies(sample_game.id, user_id=admin_user.id)

        assert game.trophies_awarded is False
        assert gm_trophy_quantity() == baseline
        event = (
            db_session.query(GameEvent)
            .filter_by(game_id=sample_game.id, action="edit")
            .order_by(GameEvent.id.desc())
            .first()
        )
        assert event is not None
        assert "retirés" in event.description
        assert event.user_id == admin_user.id

    def test_revoke_trophies_database_error_keeps_the_session_usable(
        self, db_session, sample_game, admin_user
    ):
        """A revoke that fails in the database is rolled back, so the game's commit still goes through."""

        def failing_decrement(**_kwargs):
            db_session.execute(text("SELECT 1/0"))  # aborts the transaction

        mock_trophy_service = Mock()
        mock_trophy_service.decrement_user_trophy.side_effect = failing_decrement
        service = GameService(trophy_service=mock_trophy_service)
        sample_game.status = "archived"
        sample_game.trophies_awarded = True
        db_session.commit()

        game = service.revoke_trophies(sample_game.id, user_id=admin_user.id)

        assert game.trophies_awarded is False
        mock_trophy_service.decrement_user_trophy.assert_called()
        assert (
            db_session.query(GameEvent)
            .filter_by(game_id=sample_game.id, action="edit", user_id=admin_user.id)
            .count()
            == 1
        )

    def test_revoke_trophies_not_archived_raises(self, db_session, sample_game, game_service):
        """Trophies can't be manually revoked before the game is archived."""
        sample_game.status = "open"
        sample_game.trophies_awarded = True
        db_session.commit()

        with pytest.raises(ValidationError):
            game_service.revoke_trophies(sample_game.id)

        assert sample_game.trophies_awarded is True

    def test_revoke_trophies_not_awarded_raises(self, db_session, sample_game, game_service):
        """Revoking is rejected when trophies haven't been awarded."""
        sample_game.status = "archived"
        sample_game.trophies_awarded = False
        db_session.commit()

        with pytest.raises(TrophiesNotAwardedError):
            game_service.revoke_trophies(sample_game.id)

    def test_revoke_trophies_not_found_raises(self, db_session, game_service):
        with pytest.raises(NotFoundError):
            game_service.revoke_trophies(999999)

    def test_delete_game(self, db_session, sample_game, game_service):
        game_service.delete(sample_game.slug)

        with pytest.raises(NotFoundError):
            game_service.get_by_slug(sample_game.slug)

    def test_register_player(
        self, db_session, sample_game, regular_user, mock_discord, game_service
    ):
        sample_game.status = "open"
        sample_game.role = "role_123"
        sample_game.channel = "channel_123"
        db_session.commit()

        game = game_service.register_player(sample_game.slug, regular_user.id, force=False)

        assert regular_user in game.players
        mock_discord.add_role_to_user.assert_not_called()  # not before the drain

        game_service.outbox.drain()

        mock_discord.add_role_to_user.assert_called_once_with(regular_user.id, "role_123")
        mock_discord.send_game_embed.assert_called_once_with(
            game, embed_type="register", details=EmbedDetails(player=regular_user.id)
        )

    def test_register_player_duplicate(self, db_session, sample_game, regular_user, game_service):
        sample_game.status = "open"
        sample_game.players.append(regular_user)
        db_session.commit()

        with pytest.raises(DuplicateRegistrationError):
            game_service.register_player(sample_game.slug, regular_user.id)

    def test_register_player_game_full(
        self, db_session, sample_game, regular_user, admin_user, game_service
    ):
        sample_game.status = "open"
        sample_game.party_size = 1
        sample_game.players.append(admin_user)
        db_session.commit()

        with pytest.raises(GameFullError):
            game_service.register_player(sample_game.slug, regular_user.id)

    def test_register_player_game_closed(
        self, db_session, sample_game, regular_user, game_service
    ):
        sample_game.status = "closed"
        db_session.commit()

        with pytest.raises(GameClosedError):
            game_service.register_player(sample_game.slug, regular_user.id)

    def test_register_player_force(
        self,
        db_session,
        sample_game,
        regular_user,
        admin_user,
        mock_discord,
        game_service,
    ):
        sample_game.status = "closed"
        sample_game.party_size = 1
        sample_game.players.append(admin_user)
        sample_game.role = "role_123"
        db_session.commit()

        game = game_service.register_player(sample_game.slug, regular_user.id, force=True)

        # Force should bypass both capacity and status checks
        assert regular_user in game.players
        assert len(game.players) == 2

    def test_register_player_schedule_conflict(
        self, db_session, sample_game, regular_user, admin_user, default_system, game_service
    ):
        other_game = GameFactory(
            db_session, gm_id=admin_user.id, system_id=default_system.id, status="open"
        )
        other_game.players.append(regular_user)
        sample_game.status = "open"
        db_session.commit()

        with pytest.raises(ScheduleConflictError):
            game_service.register_player(sample_game.slug, regular_user.id)

        assert regular_user not in sample_game.players

    def test_register_player_force_does_not_bypass_schedule_conflict(
        self, db_session, sample_game, regular_user, admin_user, default_system, game_service
    ):
        other_game = GameFactory(
            db_session, gm_id=admin_user.id, system_id=default_system.id, status="open"
        )
        other_game.players.append(regular_user)
        sample_game.status = "open"
        db_session.commit()

        with pytest.raises(ScheduleConflictError):
            game_service.register_player(sample_game.slug, regular_user.id, force=True)

    def test_register_player_skip_schedule_check_bypasses_conflict(
        self,
        db_session,
        sample_game,
        regular_user,
        admin_user,
        default_system,
        mock_discord,
        game_service,
    ):
        other_game = GameFactory(
            db_session, gm_id=admin_user.id, system_id=default_system.id, status="open"
        )
        other_game.players.append(regular_user)
        sample_game.status = "open"
        db_session.commit()

        game = game_service.register_player(
            sample_game.slug, regular_user.id, force=True, skip_schedule_check=True
        )

        assert regular_user in game.players

    def test_register_player_no_conflict_with_archived_game(
        self,
        db_session,
        sample_game,
        regular_user,
        admin_user,
        default_system,
        mock_discord,
        game_service,
    ):
        other_game = GameFactory(
            db_session, gm_id=admin_user.id, system_id=default_system.id, status="archived"
        )
        other_game.players.append(regular_user)
        sample_game.status = "open"
        db_session.commit()

        game = game_service.register_player(sample_game.slug, regular_user.id)

        assert regular_user in game.players

    def test_register_player_schedule_conflict_via_gm_game(
        self, db_session, sample_game, regular_user, default_system, game_service
    ):
        # regular_user GMs another game overlapping sample_game's schedule —
        # this must conflict too, not just games they play in.
        GameFactory(
            db_session,
            gm_id=regular_user.id,
            system_id=default_system.id,
            status="open",
        )
        sample_game.status = "open"
        db_session.commit()

        with pytest.raises(ScheduleConflictError):
            game_service.register_player(sample_game.slug, regular_user.id)

        assert regular_user not in sample_game.players

    def test_register_player_schedule_conflict_via_session_window(
        self, db_session, sample_game, regular_user, admin_user, default_system, game_service
    ):
        # other_game's own date/session_length window doesn't overlap
        # sample_game, but one of its extra GameSession rows does.
        other_game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            status="open",
            date=datetime(2025, 1, 1, 9, 0),
        )
        GameSessionFactory(
            db_session,
            game_id=other_game.id,
            start=sample_game.date,
            end=sample_game.date + timedelta(hours=float(sample_game.session_length)),
        )
        other_game.players.append(regular_user)
        sample_game.status = "open"
        db_session.commit()

        with pytest.raises(ScheduleConflictError):
            game_service.register_player(sample_game.slug, regular_user.id)

        assert regular_user not in sample_game.players

    def test_register_player_auto_close(
        self, db_session, sample_game, regular_user, mock_discord, game_service
    ):
        sample_game.status = "open"
        sample_game.party_size = 1
        sample_game.party_selection = False
        sample_game.role = "role_123"
        sample_game.msg_id = "msg_123"
        db_session.commit()

        game = game_service.register_player(sample_game.slug, regular_user.id, force=False)

        # Game should auto-close when reaching capacity
        assert game.status == "closed"
        assert len(game.players) == 1

    def test_unregister_player(
        self, db_session, sample_game, regular_user, mock_discord, game_service
    ):
        sample_game.status = "open"
        sample_game.role = "role_123"
        sample_game.players.append(regular_user)
        db_session.commit()

        game = game_service.unregister_player(sample_game.slug, regular_user.id)
        game_service.outbox.drain()

        assert regular_user not in game.players
        mock_discord.remove_role_from_user.assert_called_once_with(regular_user.id, "role_123")

    def test_unregister_player_not_registered(
        self, db_session, sample_game, regular_user, game_service
    ):
        with pytest.raises(ValidationError, match="not registered"):
            game_service.unregister_player(sample_game.slug, regular_user.id)

    def test_unregister_player_auto_reopen(
        self, db_session, sample_game, regular_user, mock_discord, game_service
    ):
        sample_game.status = "closed"
        sample_game.party_size = 2
        sample_game.party_selection = False
        sample_game.msg_id = "msg_123"
        sample_game.role = "role_123"
        sample_game.players.append(regular_user)
        db_session.commit()

        game = game_service.unregister_player(sample_game.slug, regular_user.id)

        # Game should reopen when below capacity
        assert game.status == "open"

    @pytest.mark.parametrize(("announce", "status"), [(False, "closed"), (True, "open")])
    def test_unregister_player_without_announcement_message(
        self,
        db_session,
        sample_game,
        regular_user,
        mock_discord,
        game_service,
        announce,
        status,
    ):
        """A silently published game stays closed; a queued announcement reopens."""
        sample_game.status = "closed"
        sample_game.party_size = 2
        sample_game.party_selection = False
        sample_game.msg_id = None
        sample_game.players.append(regular_user)
        game_service.outbox.enqueue_game_setup(sample_game, setup=True, announce=announce)
        db_session.commit()

        game = game_service.unregister_player(sample_game.slug, regular_user.id)

        assert regular_user not in game.players
        assert game.status == status

    def test_clone_game(self, db_session, sample_game, game_service):
        game_data = game_service.clone(sample_game.slug)

        assert game_data is not None
        assert game_data["name"] == sample_game.name
        assert game_data["party_size"] == 4
        assert "id" in game_data
        assert "slug" in game_data

    def test_search(self, db_session, sample_game, game_service):
        result = game_service.search(
            filters={"status": ["draft"], "game_type": ["oneshot"]},
            page=1,
            per_page=20,
            user_payload={"user_id": sample_game.gm_id, "is_admin": True},
        )

        assert result.total >= 1
        assert len(result.items) >= 1


class TestGameServicePrivateHelpers:
    """Tests for GameService private helper error paths."""

    def test_award_game_trophies_skips_on_error(self, db_session, sample_game):
        """A recipient's award failure is logged, not raised, and reported via the return value."""
        mock_trophy_service = Mock()
        mock_trophy_service.award.side_effect = Exception("Trophy DB error")

        service = GameService(trophy_service=mock_trophy_service)

        sample_game.type = "oneshot"
        db_session.commit()

        # Should not raise — error is caught per recipient inside _award_game_trophies
        result = service._award_game_trophies(sample_game)

        assert result is False
        mock_trophy_service.award.assert_called_once()

    def test_award_game_trophies_continues_past_a_failed_recipient(
        self, db_session, sample_game, regular_user
    ):
        """One recipient's failure doesn't stop the rest from being attempted."""
        mock_trophy_service = Mock()
        # The GM's award (first recipient) fails; the player's must still be attempted.
        mock_trophy_service.award.side_effect = [Exception("Trophy DB error"), None]

        service = GameService(trophy_service=mock_trophy_service)

        sample_game.type = "oneshot"
        sample_game.players.append(regular_user)
        db_session.commit()

        result = service._award_game_trophies(sample_game)

        assert result is False
        assert mock_trophy_service.award.call_count == 2

    def test_is_player_true(self, db_session, sample_game, game_service, regular_user):
        """is_player returns True when user is in the players list."""
        sample_game.players.append(regular_user)
        db_session.commit()

        assert game_service.is_player(sample_game, regular_user.id) is True

    def test_is_player_false(self, db_session, sample_game, game_service, regular_user):
        """is_player returns False when user is not in the players list."""
        assert game_service.is_player(sample_game, regular_user.id) is False

    def test_is_player_empty_players(self, db_session, sample_game, game_service):
        """is_player returns False when game has no players."""
        assert game_service.is_player(sample_game, "nonexistent_id") is False


class TestGameServiceDirectPermissions:
    """Tests for direct per-player channel permission mode (no per-game role)."""

    @pytest.fixture
    def direct_settings(self):
        """Settings service stub with direct-permission mode enabled."""
        settings = Mock()
        settings.is_direct_permissions_enabled.return_value = True
        return settings

    def test_setup_resources_skips_role_in_direct_mode(
        self, db_session, sample_game, mock_discord, direct_settings, oneshot_channel
    ):
        """Direct mode creates no role and a channel without a role overwrite."""
        service = GameService(discord_service=mock_discord, settings_service=direct_settings)

        with patch(
            "core.services.setting.SettingsService.is_direct_permissions_enabled",
            return_value=True,
        ):
            game = service.publish(sample_game.slug, silent=False, allow_past_date=True)
            service.outbox.drain()

        assert game.role is None
        assert game.channel == "mock_channel_id"
        mock_discord.create_role.assert_not_called()
        # Channel is created with role_id=None (no player-role overwrite).
        _, kwargs = mock_discord.create_channel.call_args
        assert kwargs["role_id"] is None

    def test_silent_then_open_publish_reuses_channel(
        self, db_session, sample_game, mock_discord, direct_settings, oneshot_channel
    ):
        """Re-publishing a silently-opened game must reuse its existing channel.

        Regression (v1.7.0): in direct-permission mode ``game.role`` is always
        ``None``, so the old ``not game.role or not game.channel`` guard re-ran
        resource setup on the second publish. That raised ``SessionConflictError``
        (duplicate session) and the error path then deleted the live channel.
        """
        service = GameService(discord_service=mock_discord, settings_service=direct_settings)

        # First publish: open silently -> creates session + channel, no role.
        with patch(
            "core.services.setting.SettingsService.is_direct_permissions_enabled",
            return_value=True,
        ):
            game = service.publish(sample_game.slug, silent=True, allow_past_date=True)
            service.outbox.drain()
        channel_after_silent = game.channel
        assert channel_after_silent == "mock_channel_id"
        assert game.role is None
        assert game.msg_id is None
        mock_discord.create_channel.assert_called_once()

        # Second publish: open for real. Must reuse the existing resources.
        mock_discord.send_game_embed.return_value = "announce_msg"
        service.reopen(sample_game.slug)
        game = service.publish(sample_game.slug, silent=False)
        service.outbox.drain()

        assert game.status == "open"
        assert game.channel == channel_after_silent
        assert game.msg_id == "announce_msg"
        # Setup must not run a second time...
        mock_discord.create_channel.assert_called_once()
        # ...and the live channel must never be deleted.
        mock_discord.delete_channel.assert_not_called()

    def test_register_player_grants_channel_permission(
        self, db_session, sample_game, regular_user, mock_discord, game_service
    ):
        """A roleless game grants access via a per-member channel overwrite."""
        sample_game.status = "open"
        sample_game.role = None
        sample_game.channel = "channel_123"
        db_session.commit()

        game_service.register_player(sample_game.slug, regular_user.id, force=False)
        game_service.outbox.drain()

        mock_discord.set_channel_permission.assert_called_once_with(
            "channel_123", regular_user.id, PLAYER_ROLE_PERMISSION
        )
        mock_discord.add_role_to_user.assert_not_called()

    def test_unregister_player_revokes_channel_permission(
        self, db_session, sample_game, regular_user, mock_discord, game_service
    ):
        """A roleless game revokes the per-member channel overwrite on unregister."""
        sample_game.status = "open"
        sample_game.role = None
        sample_game.channel = "channel_123"
        sample_game.players.append(regular_user)
        db_session.commit()

        game_service.unregister_player(sample_game.slug, regular_user.id)
        game_service.outbox.drain()

        mock_discord.delete_channel_permission.assert_called_once_with(
            "channel_123", regular_user.id
        )
        mock_discord.remove_role_from_user.assert_not_called()

    def test_archive_skips_role_deletion_when_no_role(
        self, db_session, sample_game, mock_discord, game_service
    ):
        """Archiving a direct-permission game deletes the channel but no role."""
        sample_game.status = "closed"
        sample_game.channel = "channel_123"
        sample_game.role = None
        db_session.commit()

        game_service.archive(sample_game.slug, award_trophies=False)
        game_service.outbox.drain()

        mock_discord.delete_channel.assert_called_once_with("channel_123")
        mock_discord.delete_role.assert_not_called()

    def test_notify_players_role_mode(self, db_session, sample_game, mock_discord, game_service):
        """Notify in role mode mentions the dedicated role in the channel message."""
        sample_game.status = "open"
        sample_game.role = "role_123"
        sample_game.channel = "channel_123"
        db_session.commit()

        game_service.notify_players(
            sample_game.slug, "Rendez-vous ce soir", user_id=sample_game.gm_id
        )

        mock_discord.send_message.assert_called_once()
        args, kwargs = mock_discord.send_message.call_args
        content, channel = args[0], args[1]
        assert "<@&role_123>" in content
        assert "Rendez-vous ce soir" in content
        assert channel == "channel_123"
        assert kwargs["allowed_mentions"] == {"parse": ["users", "roles"]}

    def test_notify_players_direct_mode_mentions_each_player(
        self, db_session, sample_game, regular_user, mock_discord, game_service
    ):
        """Notify without a role mentions every registered player individually."""
        sample_game.status = "open"
        sample_game.role = None
        sample_game.channel = "channel_123"
        sample_game.players.append(regular_user)
        db_session.commit()

        game_service.notify_players(sample_game.slug, "Coucou", user_id=sample_game.gm_id)

        content = mock_discord.send_message.call_args[0][0]
        assert f"<@{regular_user.id}>" in content
        assert "<@&" not in content

    def test_notify_players_empty_message_raises(
        self, db_session, sample_game, mock_discord, game_service
    ):
        """An empty notification message is rejected before any Discord call."""
        sample_game.channel = "channel_123"
        db_session.commit()

        with pytest.raises(ValidationError):
            game_service.notify_players(sample_game.slug, "   ", user_id=sample_game.gm_id)

        mock_discord.send_message.assert_not_called()

    def test_notify_players_refused_once_archived(
        self, db_session, sample_game, mock_discord, game_service
    ):
        """An archived game keeps its channel's id, but the channel is deleted."""
        sample_game.status = "archived"
        sample_game.channel = "channel_123"
        db_session.commit()

        with pytest.raises(ValidationError) as refused:
            game_service.notify_players(sample_game.slug, "Coucou", user_id=sample_game.gm_id)

        assert refused.value.field == "channel"
        mock_discord.send_message.assert_not_called()

    def test_notify_players_too_long_raises(
        self, db_session, sample_game, mock_discord, game_service
    ):
        """A message that overflows Discord's 2000-character limit is rejected."""
        sample_game.status = "open"
        sample_game.role = "role_123"
        sample_game.channel = "channel_123"
        db_session.commit()

        with pytest.raises(ValidationError) as exc_info:
            game_service.notify_players(sample_game.slug, "x" * 2000, user_id=sample_game.gm_id)

        assert exc_info.value.code == "MESSAGE_TOO_LONG"
        assert exc_info.value.details["overflow"] > 0
        mock_discord.send_message.assert_not_called()


class TestSendAlert:
    """Tests for GameService.send_alert (the game page's "Signaler")."""

    @pytest.fixture
    def table(self, db_session, sample_game, regular_user):
        sample_game.players.append(regular_user)
        db_session.commit()
        return sample_game

    @staticmethod
    def _task(db_session, table):
        """The admins' task the report became."""
        return (
            db_session.query(Todo)
            .filter(Todo.source == "report", Todo.body.contains(f"Partie : {table.name}"))
            .one()
        )

    def test_a_report_is_a_task_of_the_admins(self, db_session, table, mock_discord, game_service):
        game_service.send_alert(table.slug, " Souci ", table.gm_id)

        todo = self._task(db_session, table)
        assert (todo.title, todo.created_by_id) == ("Signalement", table.gm_id)
        assert todo.body.startswith("Souci\n\n")
        assert "signalement : MJ" in todo.body
        assert "concernée" not in todo.body
        assert todo.steps[0].label == TODO_REPORT_STEP
        assert [entry.action for entry in todo.logs] == ["reported"]
        assert todo.links[0] == {"kind": "game", "url": f"/annonces/{table.slug}/"}
        assert mock_discord.method_calls == []  # the outbox posts it

    def test_player_reports_the_gm_about_a_session(
        self, db_session, table, regular_user, game_service
    ):
        session = GameSessionFactory(db_session, game_id=table.id)
        details = AlertDetails(reason="gm_issue", target_id=table.gm_id, session_id=session.id)

        game_service.send_alert(table.slug, "Absent", regular_user.id, details)

        todo = self._task(db_session, table)
        assert todo.title == "Signalement : Problème avec le MJ"
        assert "signalement : Joueur·euse" in todo.body
        assert f"Personne concernée : {table.gm.name} (MJ)" in todo.body
        assert f"Session concernée : {format_human(session.start)}" in todo.body
        assert {"kind": "member", "url": f"/admin/infractions/user/{table.gm_id}"} in todo.links
        assert [e.action for e in table.events] == ["alert"]
        assert table.events[0].user_id is None

    @pytest.mark.parametrize("field", ["stranger", "oneself", "session", "reason"])
    def test_refused_without_a_task(
        self, db_session, table, default_system, mock_discord, game_service, field
    ):
        other_game = GameFactory(db_session, gm_id=table.gm_id, system_id=default_system.id)
        details, refused = {
            "stranger": (AlertDetails(target_id=UserFactory(db_session).id), "target_id"),
            "oneself": (AlertDetails(target_id=table.gm_id), "target_id"),
            "session": (
                AlertDetails(session_id=GameSessionFactory(db_session, game_id=other_game.id).id),
                "session_id",
            ),
            "reason": (AlertDetails(reason="nope"), "reason"),
        }[field]
        before = db_session.query(Todo).count()

        with pytest.raises(ValidationError) as exc_info:
            game_service.send_alert(table.slug, "x", table.gm_id, details)

        assert exc_info.value.field == refused
        assert db_session.query(Todo).count() == before


class TestGetOpenPreview:
    """Tests for GameService.get_open_preview (dashboard open-games section)."""

    def _slugs(self, games):
        return {g.slug for g in games}

    def test_returns_open_games_only(self, db_session, admin_user, default_system, game_service):
        """The preview contains only open games; a draft never appears."""
        draft = GameFactory(
            db_session, status="draft", gm_id=admin_user.id, system_id=default_system.id
        )

        data = game_service.get_open_preview({})

        assert all(g.status == "open" for g in data["open_games"])
        assert draft.slug not in self._slugs(data["open_games"])

    def test_open_hidden_counts_overflow_past_limit(
        self, db_session, admin_user, default_system, game_service
    ):
        """open_hidden reports the overflow (and the list is capped) past the limit."""
        # Isolate this user's games via a fresh GM so other seeded games don't skew counts.
        gm = UserFactory(db_session)
        limit = game_service.settings_service.get_dashboard_open_limit()
        extra = 3
        for _ in range(limit + extra):
            GameFactory(db_session, status="open", gm_id=gm.id, system_id=default_system.id)

        # Restrict the count to this GM's games by filtering on gm in the search payload.
        result = game_service.repo.search(
            {"status": ["open"], "gm_id": gm.id}, page=1, per_page=limit
        )
        assert len(result.items) == limit
        assert max(result.total - len(result.items), 0) == extra


def _follows(game_service, game, user) -> bool:
    return user.id in [viewer.user_id for viewer in game_service.list_viewers(game.id)]


class TestGameServiceViewers:
    """Tests for GameService.follow/unfollow (spectator agenda signal)."""

    def test_follow_requires_open_to_viewers(
        self, db_session, sample_game, regular_user, game_service
    ):
        sample_game.open_to_viewers = False
        db_session.commit()

        with pytest.raises(ValidationError):
            game_service.follow(sample_game.slug, regular_user.id)

    def test_follow(self, db_session, sample_game, regular_user, game_service):
        sample_game.open_to_viewers = True
        db_session.commit()

        game_service.follow(sample_game.slug, regular_user.id)

        assert _follows(game_service, sample_game, regular_user) is True

    def test_follow_is_idempotent(self, db_session, sample_game, regular_user, game_service):
        sample_game.open_to_viewers = True
        db_session.commit()

        game_service.follow(sample_game.slug, regular_user.id)
        game_service.follow(sample_game.slug, regular_user.id)  # no-op, no crash

        assert _follows(game_service, sample_game, regular_user) is True

    def test_gm_cannot_follow_own_game(self, db_session, sample_game, admin_user, game_service):
        sample_game.open_to_viewers = True
        db_session.commit()

        with pytest.raises(ValidationError):
            game_service.follow(sample_game.slug, admin_user.id)

    def test_registered_player_cannot_follow(
        self, db_session, sample_game, regular_user, mock_discord, game_service
    ):
        sample_game.open_to_viewers = True
        sample_game.status = "open"
        db_session.commit()
        game_service.register_player(sample_game.slug, regular_user.id, force=True)

        with pytest.raises(ValidationError):
            game_service.follow(sample_game.slug, regular_user.id)

    def test_registering_as_player_drops_existing_viewer_follow(
        self, db_session, sample_game, regular_user, mock_discord, game_service
    ):
        """A user is never tracked as both a player and a viewer at once."""
        sample_game.open_to_viewers = True
        sample_game.status = "open"
        db_session.commit()
        game_service.follow(sample_game.slug, regular_user.id)
        assert _follows(game_service, sample_game, regular_user) is True

        game_service.register_player(sample_game.slug, regular_user.id, force=True)

        assert _follows(game_service, sample_game, regular_user) is False

    def test_unfollow(self, db_session, sample_game, regular_user, game_service):
        sample_game.open_to_viewers = True
        db_session.commit()
        game_service.follow(sample_game.slug, regular_user.id)

        game_service.unfollow(sample_game.slug, regular_user.id)

        assert _follows(game_service, sample_game, regular_user) is False

    def test_unfollow_is_idempotent(self, db_session, sample_game, regular_user, game_service):
        game_service.unfollow(sample_game.slug, regular_user.id)  # never followed, no crash
        assert _follows(game_service, sample_game, regular_user) is False

    def test_list_viewers(self, db_session, sample_game, regular_user, game_service):
        sample_game.open_to_viewers = True
        db_session.commit()
        game_service.follow(sample_game.slug, regular_user.id)

        viewers = game_service.list_viewers(sample_game.id)

        assert [v.user_id for v in viewers] == [regular_user.id]

    def test_list_by_viewer(self, db_session, sample_game, regular_user, game_service):
        sample_game.open_to_viewers = True
        db_session.commit()
        game_service.follow(sample_game.slug, regular_user.id)

        games = game_service.list_by_viewer(regular_user.id)

        assert sample_game in games


class TestAdminUpdate:
    """Tests for GameService.admin_update()."""

    def test_admin_update_changes_gm(self, db_session, sample_game, regular_user, game_service):
        game_service.admin_update(sample_game.id, {"gm_id": regular_user.id})

        db_session.refresh(sample_game)
        assert sample_game.gm_id == regular_user.id

    def test_a_new_type_moves_the_channel_and_recolors_the_role(
        self,
        db_session,
        sample_game,
        game_service,
        mock_discord,
        oneshot_channel,
        campaign_channel,
        isolated_channel_categories,
    ):
        sample_game.status, sample_game.role = "open", "role_123"
        sample_game.channel = "900000000000000123"
        db_session.commit()
        mock_discord.get_channel.return_value = {"parent_id": oneshot_channel.id}

        game_service.admin_update(sample_game.id, {"type": "campaign"})
        game_service.outbox.drain()

        mock_discord.update_channel_parent.assert_called_once_with(
            "900000000000000123", campaign_channel.id
        )
        mock_discord.update_role_color.assert_called_once_with("role_123", Game.COLORS["campaign"])

    @pytest.mark.parametrize(
        ("channel", "role", "changes", "queued"),
        [
            ("1", None, {"type": "campaign"}, 1),
            (None, "2", {"type": "campaign"}, 1),
            (None, None, {"type": "campaign"}, 0),  # nothing on Discord yet
            ("1", "2", {"type": "oneshot", "length": "4h"}, 0),
            ("1", "2", {"type": "campaign", "channel": None, "role": None}, 0),
            ("1", "2", {"type": "campaign", "status": "archived"}, 0),  # deleted there
        ],
    )
    def test_discord_follows_a_new_type_only(
        self, db_session, sample_game, game_service, channel, role, changes, queued
    ):
        sample_game.channel, sample_game.role = channel, role
        db_session.commit()

        game_service.admin_update(sample_game.id, changes)

        tasks = db_session.query(DiscordTask).filter_by(game_id=sample_game.id)
        assert [task.task_type for task in tasks] == ["sync_game_type"] * queued

    def test_admin_update_rejects_unknown_gm_id(self, db_session, sample_game, game_service):
        """A gm_id with no matching user must raise a friendly ValidationError.

        Regression test: the admin GM picker used to be a <select> populated
        only with existing users, guaranteeing referential integrity. It is
        now a typeahead search that also accepts a raw Discord-ID fallback,
        so admin_update() must validate the id itself instead of letting an
        unresolved id hit the gm_id NOT NULL foreign key as an unhandled
        IntegrityError.
        """
        original_gm_id = sample_game.gm_id

        with pytest.raises(ValidationError) as exc_info:
            game_service.admin_update(sample_game.id, {"gm_id": "000000000000000000"})

        assert exc_info.value.field == "gm_id"
        db_session.refresh(sample_game)
        assert sample_game.gm_id == original_gm_id


class TestDisplayDate:
    """GameService.display_date: the date a game card shows."""

    NOW = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)

    @staticmethod
    def _game(date, *starts):
        return Mock(date=date, sessions=[Mock(start=start) for start in starts])

    def test_next_session(self):
        """The earliest upcoming session wins over past ones and the announced date."""
        upcoming = self.NOW + timedelta(days=3)
        game = self._game(
            self.NOW - timedelta(days=30),
            self.NOW - timedelta(days=1),
            self.NOW + timedelta(days=10),
            upcoming,
        )
        assert GameService.display_date(game, self.NOW) == upcoming

    def test_latest_past_session(self):
        """With no upcoming session, the most recent past one."""
        last = self.NOW - timedelta(days=2)
        game = self._game(self.NOW - timedelta(days=30), self.NOW - timedelta(days=9), last)
        assert GameService.display_date(game, self.NOW) == last

    def test_announced_date_without_sessions(self):
        """A game without sessions shows its announced date."""
        date = self.NOW + timedelta(days=5)
        assert GameService.display_date(self._game(date), self.NOW) == date


class TestFormDefaults:
    """The game form's starting values: new game (user defaults) and "One-shot ponctuel"."""

    @pytest.fixture
    def campaign(self, db_session, default_system, default_vtt, gm_user):
        return GameFactory(
            db_session,
            type="campaign",
            status="open",
            gm_id=gm_user.id,
            system_id=default_system.id,
            vtt_id=default_vtt.id,
            party_size=6,
            party_selection=False,
            description="Une description très spécifique à la campagne",
        )

    def test_new_game_uses_saved_defaults(self, db_session, game_service, gm_user):
        gm_user.game_defaults = {"description": "Ma trame habituelle", "party_size": 5}
        db_session.flush()

        defaults = game_service.new_game_defaults(gm_user.id)

        assert defaults["description"] == "Ma trame habituelle"
        assert defaults["party_size"] == 5
        assert defaults["type"] == "oneshot"  # app default

    def test_new_game_drops_a_deleted_system(self, db_session, game_service, gm_user):
        gm_user.game_defaults = {"system": 999999}
        db_session.flush()

        assert game_service.new_game_defaults(gm_user.id)["system"] is None

    def test_branch_carries_only_the_structure(
        self, db_session, game_service, gm_user, campaign, default_system, default_vtt
    ):
        defaults = game_service.branch_defaults(campaign.slug, gm_user.id)

        assert defaults["type"] == "oneshot"
        assert defaults["system"] == default_system.id
        assert defaults["vtt"] == default_vtt.id
        assert defaults["party_selection"] is True
        assert defaults["description"] == ""

    def test_branch_without_players_keeps_the_default_party_size(
        self, db_session, game_service, gm_user, campaign
    ):
        assert game_service.branch_defaults(campaign.slug, gm_user.id)["party_size"] == 4

    def test_branch_seats_the_campaign_headcount(
        self, db_session, game_service, gm_user, campaign, regular_user
    ):
        campaign.players.append(regular_user)
        db_session.flush()

        assert game_service.branch_defaults(campaign.slug, gm_user.id)["party_size"] == 1

    @pytest.mark.parametrize(
        ("game_type", "status"),
        [("oneshot", "open"), ("campaign", "draft"), ("campaign", "archived")],
    )
    def test_only_a_published_campaign_branches(
        self, db_session, game_service, gm_user, default_system, game_type, status
    ):
        game = GameFactory(db_session, type=game_type, status=status, system_id=default_system.id)
        with pytest.raises(GameNotBranchableError):
            game_service.branch_defaults(game.slug, gm_user.id)


class TestMoveFirstSession:
    """``update`` with ``move_first_session``."""

    @staticmethod
    def _data(game, date, **extra):
        return {
            "name": game.name,
            "type": game.type,
            "system": game.system_id,
            "description": game.description,
            "restriction": game.restriction,
            "party_size": game.party_size,
            "xp": game.xp,
            "date": date.isoformat(),
            "length": game.length,
            "session_length": game.session_length,
            "characters": game.characters,
            "move_first_session": True,
            **extra,
        }

    @staticmethod
    def _schedule(db_session, game, *starts):
        game.status = "open"
        game.channel = "chan"
        return [
            GameSessionFactory(
                db_session, game_id=game.id, start=start, end=start + timedelta(hours=2)
            )
            for start in starts
        ]

    def test_follows_the_date(self, db_session, sample_game, game_service):
        soon = now_utc().replace(microsecond=0) + timedelta(days=7)
        later, first = self._schedule(db_session, sample_game, soon + timedelta(days=20), soon)
        date = soon + timedelta(days=3)
        game_service.update(
            sample_game.slug, self._data(sample_game, date), user_id=sample_game.gm_id
        )
        assert sample_game.date == first.start == date
        assert first.end == date + timedelta(hours=2)
        assert later.start == soon + timedelta(days=20)
        events = db_session.query(GameEvent).filter_by(game_id=sample_game.id).all()
        assert {event.action for event in events} == {"edit", "edit-session"}
        with patch.object(game_service.discord, "send_game_embed") as send:
            game_service.outbox.drain()
        assert [c.kwargs.get("embed_type") or c.args[1] for c in send.call_args_list] == [
            "edit-session"
        ]

    def test_stays_without_the_option(self, db_session, sample_game, game_service):
        soon = now_utc().replace(microsecond=0) + timedelta(days=7)
        (first,) = self._schedule(db_session, sample_game, soon)
        data = self._data(sample_game, soon + timedelta(days=3))
        del data["move_first_session"]
        game_service.update(sample_game.slug, data)
        assert first.start == soon

    @pytest.mark.parametrize(
        ("session_days", "date_days", "status"),
        [(-2, 3, "open"), (7, -1, "open"), (None, 3, "open"), (7, 3, "archived")],
    )
    def test_locked(self, db_session, sample_game, game_service, session_days, date_days, status):
        now = now_utc().replace(microsecond=0)
        starts = [] if session_days is None else [now + timedelta(days=session_days)]
        self._schedule(db_session, sample_game, *starts)
        sample_game.status = status
        db_session.commit()
        before = sample_game.date
        with pytest.raises(ValidationError) as refused:
            game_service.update(
                sample_game.slug, self._data(sample_game, now + timedelta(days=date_days))
            )
        assert refused.value.code == "FIRST_SESSION_LOCKED"
        assert sample_game.date == before

    def test_conflict_saves_nothing(self, db_session, sample_game, game_service):
        soon = now_utc().replace(microsecond=0) + timedelta(days=7)
        first, second = self._schedule(db_session, sample_game, soon, soon + timedelta(days=7))
        db_session.commit()
        before = sample_game.date
        with pytest.raises(SessionConflictError):
            game_service.update(sample_game.slug, self._data(sample_game, second.start))
        assert first.start == soon
        assert sample_game.date == before
