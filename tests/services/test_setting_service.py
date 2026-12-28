"""Tests for the SettingsService configuration resolver."""

from unittest.mock import patch

import pytest
from flask import current_app

from core.exceptions import ValidationError
from core.extensions import db
from core.models import AppSetting
from core.services.setting import OVERRIDABLE_SETTINGS, SettingsService


@pytest.fixture(autouse=True)
def clean_app_settings(db_session):
    """Ensure the app_setting table is empty around each test.

    The local test database is not rolled back between runs, and these tests
    use fixed keys, so we clear overrides before and after each test.
    """
    db_session.query(AppSetting).delete()
    db_session.commit()
    yield
    db_session.query(AppSetting).delete()
    db_session.commit()


class TestSettingsService:
    def test_get_falls_back_to_env(self, db_session):
        """With no override, get() returns the app.config (env) value."""
        service = SettingsService()
        assert service.get("DISCORD_GM_ROLE_ID") == current_app.config["DISCORD_GM_ROLE_ID"]

    def test_get_returns_override(self, db_session):
        """A stored override takes precedence over the env value."""
        service = SettingsService()
        service.set("DISCORD_GM_ROLE_ID", "4242")
        assert service.get("DISCORD_GM_ROLE_ID") == "4242"

    def test_empty_value_clears_override(self, db_session):
        """Setting an empty value removes the override and restores the env value."""
        service = SettingsService()
        service.set("POSTS_CHANNEL_ID", "4343")
        assert service.get("POSTS_CHANNEL_ID") == "4343"

        service.set("POSTS_CHANNEL_ID", "   ")
        assert db_session.get(AppSetting, "POSTS_CHANNEL_ID") is None
        assert service.get("POSTS_CHANNEL_ID") == current_app.config["POSTS_CHANNEL_ID"]

    def test_set_rejects_non_overridable_key(self, db_session):
        """Secrets and other non-allowlisted keys cannot be overridden."""
        service = SettingsService()
        with pytest.raises(ValidationError):
            service.set("DISCORD_BOT_TOKEN", "leak")

    def test_set_many_rejects_unknown_keys(self, db_session):
        """set_many validates every key before writing anything."""
        service = SettingsService()
        with pytest.raises(ValidationError):
            service.set_many({"DISCORD_GM_ROLE_ID": "42", "SECRET": "nope"})
        # Nothing should have been persisted.
        assert db_session.get(AppSetting, "DISCORD_GM_ROLE_ID") is None

    def test_set_many_applies_and_records_author(self, db_session):
        """set_many persists each override with the author id."""
        service = SettingsService()
        with patch("core.services.setting.get_user_roles", return_value=["4242"]):
            service.set_many(
                {"DISCORD_ADMIN_ROLE_ID": "4242", "DISCORD_PLAYER_ROLE_ID": ""},
                updated_by_id="admin-123",
            )
        stored = db_session.get(AppSetting, "DISCORD_ADMIN_ROLE_ID")
        assert stored.value == "4242"
        assert stored.updated_by_id == "admin-123"
        # Empty value was not stored.
        assert db_session.get(AppSetting, "DISCORD_PLAYER_ROLE_ID") is None

    def test_the_gms_rules_have_an_https_address(self, db_session):
        service = SettingsService()
        service.set("GM_RULES_URL", " https://discord.com/channels/1/2 ")
        assert service.get("GM_RULES_URL") == "https://discord.com/channels/1/2"
        for value in ("http://a.fr", "club-jdr.fr/mj", "https://", "https://a.fr x", "#mj"):
            with pytest.raises(ValidationError) as error:
                service.set("GM_RULES_URL", value)
            assert error.value.field == "GM_RULES_URL"

    def test_how_to_get_the_gm_role(self, db_session):
        """From the staff only unless set; an unknown way is refused."""
        service = SettingsService()
        assert service.get_gm_role_mode() == "given"
        service.update(operational={"gm_role_mode": "request"})
        assert service.get_gm_role_mode() == "request"
        with pytest.raises(ValidationError) as error:
            service.update(operational={"gm_role_mode": "free"})
        assert error.value.field == "gm_role_mode"

    def test_the_rules_of_the_admins_votes(self, db_session):
        service = SettingsService()
        assert (service.get_decision_majority(), service.is_decision_closed_early()) == (
            "two_thirds",
            True,
        )
        service.update(
            operational={"decision_majority": "unanimity", "decision_closes_early": False}
        )
        assert (service.get_decision_majority(), service.is_decision_closed_early()) == (
            "unanimity",
            False,
        )
        with pytest.raises(ValidationError) as error:
            service.update(operational={"decision_majority": "half"})
        assert error.value.field == "decision_majority"

    def test_the_minimum_of_votes_of_the_admins_votes(self, db_session):
        service = SettingsService()
        assert service.get_decision_min_votes() == 3
        service.update(operational={"decision_min_votes": 1})
        assert service.get_decision_min_votes() == 1
        for wrong in (0, 21, "trois"):
            with pytest.raises(ValidationError) as error:
                service.update(operational={"decision_min_votes": wrong})
            assert error.value.field == "decision_min_votes"
        assert service.get_decision_min_votes() == 1

    def test_the_hour_of_the_projects_reminders(self, db_session):
        service = SettingsService()
        assert service.get_project_reminder_hour() == 10
        service.update(operational={"project_reminder_hour": 0})
        assert service.get_project_reminder_hour() == 0
        service.update(operational={"project_reminder_hour": "18"})
        assert service.get_project_reminder_hour() == 18
        for wrong in (24, -1, "9h", True, None):
            with pytest.raises(ValidationError) as error:
                service.update(operational={"project_reminder_hour": wrong})
            assert error.value.field == "project_reminder_hour"

    def test_discord_invite_is_stored_as_a_code(self, db_session):
        """A pasted invite link is reduced to its code."""
        service = SettingsService()
        service.set_many({"DISCORD_INVITE": "https://discord.gg/abc123"})
        assert service.get("DISCORD_INVITE") == "abc123"
        service.set("DISCORD_INVITE", "")
        assert service.get("DISCORD_INVITE") == current_app.config["DISCORD_INVITE"]

    def test_invalid_discord_invite_stores_nothing(self, db_session):
        """An invalid invite is refused, with the other overrides of the call."""
        service = SettingsService()
        with pytest.raises(ValidationError) as error:
            service.set_many(
                {"DISCORD_GM_ROLE_ID": "42", "DISCORD_INVITE": "https://example.com/x"}
            )
        assert error.value.field == "DISCORD_INVITE"
        assert db_session.get(AppSetting, "DISCORD_GM_ROLE_ID") is None

    @pytest.mark.parametrize(
        "key",
        [i["key"] for i in OVERRIDABLE_SETTINGS if i["key"].endswith("_ID")],
    )
    @pytest.mark.parametrize("value", ["abc", "12 34", "<@&42>", "-1", "٤٢"])
    def test_discord_ids_are_digits(self, db_session, key, value):
        with pytest.raises(ValidationError) as error:
            SettingsService().set_many({key: value})
        assert error.value.field == key
        assert db_session.get(AppSetting, key) is None

    def test_admin_role_the_author_lacks_is_refused(self, db_session):
        """Nothing of the call is stored, whether through set or set_many."""
        service = SettingsService()
        with patch("core.services.setting.get_user_roles", return_value=["1"]):
            with pytest.raises(ValidationError) as error:
                service.set_many(
                    {"DISCORD_GM_ROLE_ID": "42", "DISCORD_ADMIN_ROLE_ID": "4242"}, "admin-123"
                )
            with pytest.raises(ValidationError):
                service.set("DISCORD_ADMIN_ROLE_ID", "4242", "admin-123")
        assert error.value.field == "DISCORD_ADMIN_ROLE_ID"
        assert db_session.query(AppSetting).count() == 0

    def test_going_back_to_an_admin_role_the_author_lacks_is_refused(self, db_session):
        service = SettingsService()
        service.set("DISCORD_ADMIN_ROLE_ID", "4242")
        with (
            patch("core.services.setting.get_user_roles", return_value=["4242"]),
            pytest.raises(ValidationError),
        ):
            service.set("DISCORD_ADMIN_ROLE_ID", "", "admin-123")
        assert service.get("DISCORD_ADMIN_ROLE_ID") == "4242"

    def test_unchanged_admin_role_needs_no_lookup(self, db_session):
        """The settings page sends every override, changed or not."""
        with patch("core.services.setting.get_user_roles") as roles:
            SettingsService().set_many({"DISCORD_ADMIN_ROLE_ID": None}, "admin-123")
        roles.assert_not_called()

    @pytest.mark.parametrize(
        ("overrides", "operational"),
        [
            ({"POSTS_CHANNEL_ID": "42"}, {"games_per_page": 24, "dashboard_open_limit": 0}),
            ({"POSTS_CHANNEL_ID": "42"}, {"direct_permissions": True, "role_auto_threshold": -1}),
            ({"POSTS_CHANNEL_ID": "42"}, {"unknown": 1}),
            ({"POSTS_CHANNEL_ID": "abc"}, {"games_per_page": 24}),
        ],
    )
    def test_update_is_all_or_nothing(self, db_session, overrides, operational):
        with pytest.raises(ValidationError):
            SettingsService().update(overrides, operational)
        assert db_session.query(AppSetting).count() == 0

    def test_update_commits_once(self, db_session):
        service = SettingsService()
        with patch.object(db.session, "commit", wraps=db.session.commit) as commit:
            service.update(
                {"POSTS_CHANNEL_ID": "42"}, {"games_per_page": 24, "direct_permissions": True}
            )
        commit.assert_called_once()
        assert service.get("POSTS_CHANNEL_ID") == "42"
        assert service.get_games_per_page() == 24
        assert service.is_direct_permissions_enabled() is True

    def test_direct_permissions_default_disabled(self, db_session):
        """With no stored value, direct-permission mode is off."""
        service = SettingsService()
        assert service.is_direct_permissions_enabled() is False

    def test_direct_permissions_round_trip(self, db_session):
        """Enabling then disabling direct-permission mode round-trips."""
        service = SettingsService()
        service.set_direct_permissions(True, updated_by_id="admin-1")
        assert service.is_direct_permissions_enabled() is True
        service.set_direct_permissions(False)
        assert service.is_direct_permissions_enabled() is False

    def test_role_auto_threshold_default(self, db_session):
        """Unset threshold falls back to the constant default."""
        from config.constants import DISCORD_ROLE_AUTO_THRESHOLD_DEFAULT

        service = SettingsService()
        assert service.get_role_auto_threshold() == DISCORD_ROLE_AUTO_THRESHOLD_DEFAULT

    def test_role_auto_threshold_round_trip(self, db_session):
        """A stored threshold is read back as an integer."""
        service = SettingsService()
        service.set_role_auto_threshold(200, updated_by_id="admin-1")
        assert service.get_role_auto_threshold() == 200

    def test_role_auto_threshold_rejects_invalid(self, db_session):
        """Non-positive or non-integer thresholds are rejected."""
        service = SettingsService()
        with pytest.raises(ValidationError):
            service.set_role_auto_threshold("nope")
        with pytest.raises(ValidationError):
            service.set_role_auto_threshold(0)

    def test_games_per_page_default(self, db_session):
        """Unset page size falls back to the constant default."""
        from config.constants import GAMES_PER_PAGE

        service = SettingsService()
        assert service.get_games_per_page() == GAMES_PER_PAGE

    def test_games_per_page_round_trip(self, db_session):
        """A stored page size is read back as an integer."""
        service = SettingsService()
        service.set_games_per_page(24, updated_by_id="admin-1")
        assert service.get_games_per_page() == 24

    def test_games_per_page_rejects_invalid(self, db_session):
        """Non-integer, non-positive and over-bound page sizes are rejected."""
        from config.constants import GAMES_PER_PAGE_MAX

        service = SettingsService()
        with pytest.raises(ValidationError):
            service.set_games_per_page("nope")
        with pytest.raises(ValidationError):
            service.set_games_per_page(0)
        with pytest.raises(ValidationError):
            service.set_games_per_page(GAMES_PER_PAGE_MAX + 1)

    def test_games_per_page_invalid_stored_falls_back(self, db_session):
        """A corrupted stored value falls back to the default."""
        from config.constants import GAMES_PER_PAGE
        from core.services.setting import GAMES_PER_PAGE_KEY

        db_session.add(AppSetting(key=GAMES_PER_PAGE_KEY, value="not-an-int"))
        db_session.commit()
        assert SettingsService().get_games_per_page() == GAMES_PER_PAGE

    def test_profile_refresh_batch_size_default(self, db_session):
        """Unset batch size falls back to the constant default."""
        from config.constants import PROFILE_REFRESH_BATCH_SIZE_DEFAULT

        service = SettingsService()
        assert service.get_profile_refresh_batch_size() == PROFILE_REFRESH_BATCH_SIZE_DEFAULT

    def test_profile_refresh_batch_size_round_trip(self, db_session):
        """A stored batch size is read back as an integer."""
        service = SettingsService()
        service.set_profile_refresh_batch_size(30, updated_by_id="admin-1")
        assert service.get_profile_refresh_batch_size() == 30

    def test_profile_refresh_batch_size_rejects_invalid(self, db_session):
        """Non-integer, non-positive and over-bound batch sizes are rejected."""
        from config.constants import PROFILE_REFRESH_BATCH_SIZE_MAX

        service = SettingsService()
        with pytest.raises(ValidationError):
            service.set_profile_refresh_batch_size("nope")
        with pytest.raises(ValidationError):
            service.set_profile_refresh_batch_size(0)
        with pytest.raises(ValidationError):
            service.set_profile_refresh_batch_size(PROFILE_REFRESH_BATCH_SIZE_MAX + 1)

    def test_category_auto_threshold_default(self, db_session):
        """Unset category threshold falls back to the constant default."""
        from config.constants import DISCORD_CATEGORY_AUTO_THRESHOLD_DEFAULT

        service = SettingsService()
        assert service.get_category_auto_threshold() == DISCORD_CATEGORY_AUTO_THRESHOLD_DEFAULT

    def test_category_auto_threshold_round_trip(self, db_session):
        """A stored category threshold is read back as an integer."""
        service = SettingsService()
        service.set_category_auto_threshold(40, updated_by_id="admin-1")
        assert service.get_category_auto_threshold() == 40

    def test_category_auto_threshold_rejects_invalid(self, db_session):
        """Non-integer, non-positive and over-cap thresholds are rejected."""
        from config.constants import DISCORD_CATEGORY_CHANNEL_LIMIT

        service = SettingsService()
        with pytest.raises(ValidationError):
            service.set_category_auto_threshold("nope")
        with pytest.raises(ValidationError):
            service.set_category_auto_threshold(0)
        with pytest.raises(ValidationError):
            service.set_category_auto_threshold(DISCORD_CATEGORY_CHANNEL_LIMIT + 1)

    def test_category_name_templates_default(self, db_session):
        """Unset templates fall back to the code defaults."""
        from config.constants import CATEGORY_NAME_TEMPLATES

        service = SettingsService()
        assert service.get_category_name_templates() == CATEGORY_NAME_TEMPLATES

    def test_category_name_templates_round_trip(self, db_session):
        """Stored templates are merged over the defaults, per type."""
        from config.constants import GAME_TYPE_CAMPAIGN, GAME_TYPE_ONESHOT

        service = SettingsService()
        service.set_category_name_templates(
            {
                GAME_TYPE_CAMPAIGN: "CAMP {n}",
                GAME_TYPE_ONESHOT: "OS {n}",
            },
            updated_by_id="admin-1",
        )
        templates = service.get_category_name_templates()
        assert templates[GAME_TYPE_CAMPAIGN] == "CAMP {n}"
        assert templates[GAME_TYPE_ONESHOT] == "OS {n}"

    def test_category_name_templates_reject_invalid(self, db_session):
        """Empty templates, missing {n}, and unknown types are rejected."""
        from config.constants import GAME_TYPE_CAMPAIGN, GAME_TYPE_ONESHOT

        service = SettingsService()
        with pytest.raises(ValidationError):
            service.set_category_name_templates({GAME_TYPE_CAMPAIGN: "   "})
        with pytest.raises(ValidationError):
            service.set_category_name_templates({GAME_TYPE_ONESHOT: "no placeholder"})
        with pytest.raises(ValidationError):
            service.set_category_name_templates({"unknown": "X {n}"})

    @pytest.mark.parametrize(
        "template",
        [
            "{n} {x}",
            "{n} {}",
            "{n} {0}",
            "{n} {n.x}",
            "{n} {n:>9999999999}",
            "{n} {n!r}",
            "{n} {",
            "{{n}}",
        ],
    )
    def test_category_name_templates_take_n_alone(self, db_session, template):
        """A template that cannot be formatted would break every category creation."""
        with pytest.raises(ValidationError) as error:
            SettingsService().set_category_name_templates({"oneshot": template})
        assert error.value.field == "oneshot"

    @pytest.mark.parametrize(
        ("threshold", "templates"), [(40, {"oneshot": "{n} {x}"}), (0, {"oneshot": "OS {n}"})]
    )
    def test_category_settings_are_all_or_nothing(self, db_session, threshold, templates):
        with pytest.raises(ValidationError):
            SettingsService().update_category_settings(threshold, templates)
        assert db_session.query(AppSetting).count() == 0

    def test_category_settings_keep_what_is_left_out(self, db_session):
        service = SettingsService()
        service.update_category_settings(40, {"oneshot": "OS {n}"})
        service.update_category_settings(name_templates={"campaign": "CAMP {n}"})
        assert service.get_category_auto_threshold() == 40
        templates = service.get_category_name_templates()
        assert (templates["oneshot"], templates["campaign"]) == ("OS {n}", "CAMP {n}")

    def test_get_effective_describes_all_keys(self, db_session):
        """get_effective() exposes env, override and effective values per key."""
        service = SettingsService()
        service.set("DISCORD_GUILD_NAME", "Custom Guild")
        effective = {item["key"]: item for item in service.get_effective()}

        assert len(effective) == len(OVERRIDABLE_SETTINGS)
        guild = effective["DISCORD_GUILD_NAME"]
        assert guild["override"] == "Custom Guild"
        assert guild["effective"] == "Custom Guild"
        assert guild["env_value"] == current_app.config["DISCORD_GUILD_NAME"]


def test_every_discord_id_setting_says_what_it_names():
    """The settings page offers a channel, forum or role by name for each Discord id."""
    for item in OVERRIDABLE_SETTINGS:
        key = item["key"]
        if key.endswith(("_CHANNEL_ID", "_FORUM_ID", "_ROLE_ID")):
            expected = (
                "forum" if key.endswith("_FORUM_ID") else "role" if "ROLE" in key else "text"
            )
            assert item.get("pick") == expected, key
        else:
            assert "pick" not in item, key
        if key.endswith(("_CHANNEL_ID", "_FORUM_ID")):
            assert item.get("when_empty"), f"{key}: say what is off while it is empty"
