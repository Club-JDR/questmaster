"""Unit tests for core.utils.game_embeds module.

Tests the Discord embed builder functions which return (embed_dict, channel_id) tuples.
Uses lightweight mock objects instead of real SQLAlchemy models since these are pure
formatting functions that only read attributes.
"""

from datetime import datetime
from types import SimpleNamespace

from config.constants import (
    EMBED_COLOR_BLUE,
    EMBED_COLOR_DEFAULT,
    EMBED_COLOR_GREEN,
    EMBED_COLOR_RED,
    EMBED_COLOR_YELLOW,
    SESSION_REMINDER_HORIZON_HOURS,
)
from config.settings import Settings
from core.utils.game_embeds import (
    _build_embed_fields,
    _build_embed_title,
    _build_restriction_message,
    _get_embed_color,
    _get_session_type,
    build_add_session_embed,
    build_alert_embed,
    build_annonce_components,
    build_annonce_details_embed,
    build_annonce_embed,
    build_delete_session_embed,
    build_edit_session_embed,
    build_notify_content,
    build_register_embed,
    build_session_reminder_embed,
    player_mentions,
)

# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------


def _make_game(**overrides):
    """Create a minimal game-like object with sensible defaults."""
    defaults = {
        "name": "Test Game",
        "slug": "test-game",
        "type": "oneshot",
        "status": "open",
        "restriction": "all",
        "restriction_tags": None,
        "date": datetime(2026, 3, 15, 14, 0),
        "length": "4h",
        "img": "https://example.com/img.png",
        "channel": "channel_123",
        "role": "role_456",
        "gm_id": "gm_789",
        "gm": SimpleNamespace(name="TestGM"),
        "system": SimpleNamespace(name="D&D 5e"),
        "special_event": None,
        "open_to_viewers": False,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _make_special_event(**overrides):
    """Create a minimal special-event-like object."""
    defaults = {
        "name": "CthulhuFest",
        "emoji": "\U0001f419",
        "color": 15360,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


# ---------------------------------------------------------------------------
# _build_restriction_message
# ---------------------------------------------------------------------------


class TestBuildRestrictionMessage:
    def test_all_restriction(self):
        game = _make_game(restriction="all")
        assert _build_restriction_message(game) == ":green_circle: Tout public"

    def test_16_plus_restriction(self):
        game = _make_game(restriction="16+")
        assert _build_restriction_message(game) == ":yellow_circle: 16+"

    def test_18_plus_restriction(self):
        game = _make_game(restriction="18+")
        assert _build_restriction_message(game) == ":red_circle: 18+"

    def test_unknown_restriction_defaults_to_18_plus(self):
        game = _make_game(restriction="unknown")
        assert _build_restriction_message(game) == ":red_circle: 18+"

    def test_restriction_with_tags(self):
        game = _make_game(restriction="16+", restriction_tags="violence, horreur")
        result = _build_restriction_message(game)
        assert result == ":yellow_circle: 16+ violence, horreur"

    def test_restriction_tags_none(self):
        game = _make_game(restriction="all", restriction_tags=None)
        result = _build_restriction_message(game)
        assert "Tout public" in result
        assert result.endswith("Tout public")


# ---------------------------------------------------------------------------
# _build_embed_title
# ---------------------------------------------------------------------------


class TestBuildEmbedTitle:
    def test_basic_title(self):
        game = _make_game(name="My Game", status="open")
        assert _build_embed_title(game) == "My Game"

    def test_closed_game_shows_complet(self):
        game = _make_game(name="My Game", status="closed")
        assert _build_embed_title(game) == "My Game (complet)"

    def test_special_event_with_emoji(self):
        event = _make_special_event(emoji="\U0001f419")
        game = _make_game(name="My Game", special_event=event)
        title = _build_embed_title(game)
        assert title == "\U0001f419 My Game \U0001f419"

    def test_special_event_without_emoji(self):
        event = _make_special_event(emoji=None)
        game = _make_game(name="My Game", special_event=event)
        assert _build_embed_title(game) == "My Game"

    def test_special_event_empty_emoji(self):
        event = _make_special_event(emoji="")
        game = _make_game(name="My Game", special_event=event)
        assert _build_embed_title(game) == "My Game"

    def test_closed_with_special_event(self):
        event = _make_special_event(emoji="\U0001f3b2")
        game = _make_game(name="Dice Night", status="closed", special_event=event)
        title = _build_embed_title(game)
        assert "(complet)" in title
        assert "\U0001f3b2" in title


# ---------------------------------------------------------------------------
# _get_session_type
# ---------------------------------------------------------------------------


class TestGetSessionType:
    def test_oneshot(self):
        game = _make_game(type="oneshot")
        assert _get_session_type(game) == "OS"

    def test_campaign(self):
        game = _make_game(type="campaign")
        assert _get_session_type(game) == "Campagne"

    def test_special_event_overrides_type(self):
        event = _make_special_event(name="CthulhuFest")
        game = _make_game(type="oneshot", special_event=event)
        assert _get_session_type(game) == "Événement spécial : CthulhuFest"


# ---------------------------------------------------------------------------
# _get_embed_color
# ---------------------------------------------------------------------------


class TestGetEmbedColor:
    def test_oneshot_color(self):
        game = _make_game(type="oneshot")
        assert _get_embed_color(game) == 0x198754

    def test_campaign_color(self):
        game = _make_game(type="campaign")
        assert _get_embed_color(game) == 0x0D6EFD

    def test_unknown_type_returns_default(self):
        game = _make_game(type="unknown")
        assert _get_embed_color(game) == EMBED_COLOR_DEFAULT

    def test_special_event_integer_color(self):
        event = _make_special_event(color=15360)
        game = _make_game(special_event=event)
        assert _get_embed_color(game) == 15360

    def test_special_event_hex_string_color(self):
        event = _make_special_event(color="#FF5733")
        game = _make_game(special_event=event)
        assert _get_embed_color(game) == 0xFF5733

    def test_special_event_hex_string_no_hash(self):
        event = _make_special_event(color="FF5733")
        game = _make_game(special_event=event)
        assert _get_embed_color(game) == 0xFF5733

    def test_special_event_invalid_hex_returns_default(self):
        event = _make_special_event(color="not-a-color")
        game = _make_game(special_event=event)
        assert _get_embed_color(game) == EMBED_COLOR_DEFAULT

    def test_special_event_none_color_uses_game_type(self):
        event = _make_special_event(color=None)
        game = _make_game(type="oneshot", special_event=event)
        assert _get_embed_color(game) == 0x198754


# ---------------------------------------------------------------------------
# _build_embed_fields
# ---------------------------------------------------------------------------


class TestBuildEmbedFields:
    def test_returns_six_fields(self):
        game = _make_game()
        fields = _build_embed_fields(game, "OS", ":green_circle: Tout public")
        assert len(fields) == 6

    def test_field_names(self):
        game = _make_game()
        fields = _build_embed_fields(game, "OS", ":green_circle: Tout public")
        names = [f["name"] for f in fields]
        assert names == [
            "MJ",
            "Système",
            "Type de session",
            "Date",
            "Durée",
            "Avertissement",
        ]

    def test_no_inline_registration_link(self):
        """The registration link moved to a button, not an inline field."""
        game = _make_game(slug="my-game")
        fields = _build_embed_fields(game, "OS", "restriction")
        assert all("inscrire" not in f["name"].lower() for f in fields)

    def test_gm_name_in_fields(self):
        game = _make_game(gm=SimpleNamespace(name="Alice"))
        fields = _build_embed_fields(game, "OS", "restriction")
        assert fields[0]["value"] == "Alice"

    def test_system_name_in_fields(self):
        game = _make_game(system=SimpleNamespace(name="Pathfinder"))
        fields = _build_embed_fields(game, "OS", "restriction")
        assert fields[1]["value"] == "Pathfinder"

    def test_session_type_in_fields(self):
        game = _make_game()
        fields = _build_embed_fields(game, "Campagne", "restriction")
        assert fields[2]["value"] == "Campagne"

    def test_closed_game_strikethrough(self):
        game = _make_game(status="closed")
        fields = _build_embed_fields(game, "OS", "restriction")
        for field in fields:
            assert field["value"].startswith("~~")
            assert field["value"].endswith("~~")

    def test_open_game_no_strikethrough(self):
        game = _make_game(status="open")
        fields = _build_embed_fields(game, "OS", "restriction")
        for field in fields:
            assert not field["value"].startswith("~~")

    def test_open_to_viewers_adds_spectator_field(self):
        game = _make_game(open_to_viewers=True)
        fields = _build_embed_fields(game, "OS", "restriction")
        assert len(fields) == 7
        assert fields[-1]["name"] == "Spectateur·ices"

    def test_open_to_viewers_false_omits_spectator_field(self):
        game = _make_game(open_to_viewers=False)
        fields = _build_embed_fields(game, "OS", "restriction")
        assert len(fields) == 6

    def test_spectator_field_not_struck_through_when_closed(self):
        """A closed (full) game can still be open to spectators — must stay legible."""
        game = _make_game(status="closed", open_to_viewers=True)
        fields = _build_embed_fields(game, "OS", "restriction")
        spectator_field = fields[-1]
        assert spectator_field["name"] == "Spectateur·ices"
        assert not spectator_field["value"].startswith("~~")


# ---------------------------------------------------------------------------
# build_annonce_embed
# ---------------------------------------------------------------------------


class TestBuildAnnonceEmbed:
    def test_returns_tuple(self, embed_app):
        with embed_app.app_context():
            game = _make_game()
            result = build_annonce_embed(game)
            assert isinstance(result, tuple)
            assert len(result) == 2

    def test_embed_has_required_keys(self, embed_app):
        with embed_app.app_context():
            game = _make_game()
            embed, _ = build_annonce_embed(game)
            assert "title" in embed
            assert "color" in embed
            assert "fields" in embed
            assert "image" in embed
            assert "footer" in embed

    def test_channel_is_posts_channel(self, embed_app):
        with embed_app.app_context():
            game = _make_game()
            _, channel_id = build_annonce_embed(game)
            assert channel_id == "test_posts_ch"

    def test_image_url(self, embed_app):
        with embed_app.app_context():
            game = _make_game(img="https://example.com/image.png")
            embed, _ = build_annonce_embed(game)
            assert embed["image"]["url"] == "https://example.com/image.png"

    def test_image_http_url(self, embed_app):
        with embed_app.app_context():
            game = _make_game(img="http://example.com/image.png")
            embed, _ = build_annonce_embed(game)
            assert embed["image"]["url"] == "http://example.com/image.png"

    def test_data_uri_image_excluded(self, embed_app):
        with embed_app.app_context():
            game = _make_game(img="data:image/png;base64,iVBORw0KGgo=")
            embed, _ = build_annonce_embed(game)
            assert "image" not in embed

    def test_empty_image_excluded(self, embed_app):
        with embed_app.app_context():
            game = _make_game(img="")
            embed, _ = build_annonce_embed(game)
            assert "image" not in embed

    def test_none_image_excluded(self, embed_app):
        with embed_app.app_context():
            game = _make_game(img=None)
            embed, _ = build_annonce_embed(game)
            assert "image" not in embed

    def test_ftp_image_excluded(self, embed_app):
        with embed_app.app_context():
            game = _make_game(img="ftp://example.com/image.png")
            embed, _ = build_annonce_embed(game)
            assert "image" not in embed


# ---------------------------------------------------------------------------
# build_annonce_components
# ---------------------------------------------------------------------------


class TestBuildAnnonceComponents:
    def test_returns_single_link_button(self):
        game = _make_game(slug="my-game")
        components = build_annonce_components(game)
        assert len(components) == 1
        buttons = components[0]["components"]
        assert len(buttons) == 1
        assert buttons[0]["style"] == 5  # link button
        assert buttons[0]["label"] == "S'inscrire"

    def test_button_points_to_game_url(self):
        game = _make_game(slug="my-game")
        components = build_annonce_components(game)
        assert (
            components[0]["components"][0]["url"]
            == f"{Settings.QUESTMASTER_BASE_URL}/annonces/my-game/"
        )

    def test_closed_game_shows_consulter_button(self):
        game = _make_game(slug="my-game", status="closed")
        components = build_annonce_components(game)
        assert len(components) == 1
        buttons = components[0]["components"]
        assert len(buttons) == 1
        assert buttons[0]["style"] == 5  # link button
        assert buttons[0]["label"] == "Consulter"
        assert buttons[0]["url"] == f"{Settings.QUESTMASTER_BASE_URL}/annonces/my-game/"

    def test_open_game_shows_inscrire_button(self):
        game = _make_game(status="open")
        assert build_annonce_components(game)[0]["components"][0]["label"] == "S'inscrire"


# ---------------------------------------------------------------------------
# build_annonce_details_embed
# ---------------------------------------------------------------------------


class TestBuildAnnonceDetailsEmbed:
    def test_returns_tuple_with_game_channel(self):
        game = _make_game(channel="game_ch_123")
        _, channel_id = build_annonce_details_embed(game)
        assert channel_id == "game_ch_123"

    def test_embed_title(self):
        game = _make_game()
        embed, _ = build_annonce_details_embed(game)
        assert embed["title"] == "Tout est prêt."

    def test_embed_color_is_blue(self):
        game = _make_game()
        embed, _ = build_annonce_details_embed(game)
        assert embed["color"] == EMBED_COLOR_BLUE

    def test_description_contains_gm_mention(self):
        game = _make_game(gm_id="gm_999")
        embed, _ = build_annonce_details_embed(game)
        assert "<@gm_999>" in embed["description"]

    def test_description_contains_role_mention(self):
        game = _make_game(role="role_abc")
        embed, _ = build_annonce_details_embed(game)
        assert "<@&role_abc>" in embed["description"]

    def test_direct_mode_omits_role_line(self):
        """Without a role, the details embed shows no role mention."""
        game = _make_game(role=None)
        embed, _ = build_annonce_details_embed(game)
        assert "<@&" not in embed["description"]
        assert "rôle associé" not in embed["description"]

    def test_description_contains_game_url(self):
        game = _make_game(slug="my-slug")
        embed, _ = build_annonce_details_embed(game)
        assert f"{Settings.QUESTMASTER_BASE_URL}/annonces/my-slug" in embed["description"]

    def test_description_mentions_ajouter_session_command(self):
        game = _make_game()
        embed, _ = build_annonce_details_embed(game)
        assert "/ajouter-session" in embed["description"]

    def test_description_mentions_ajouter_session_button(self):
        game = _make_game()
        embed, _ = build_annonce_details_embed(game)
        assert "Ajouter une session" in embed["description"]

    def test_description_mentions_signaler_command(self):
        game = _make_game()
        embed, _ = build_annonce_details_embed(game)
        assert "/signaler" in embed["description"]


# ---------------------------------------------------------------------------
# player_mentions
# ---------------------------------------------------------------------------


class TestPlayerMentions:
    def test_role_mode_returns_role_mention(self):
        game = _make_game(role="role_42")
        assert player_mentions(game) == "<@&role_42>"

    def test_direct_mode_mentions_each_player(self):
        game = _make_game(
            role=None,
            players=[SimpleNamespace(id="u1"), SimpleNamespace(id="u2")],
        )
        assert player_mentions(game) == "<@u1> <@u2>"

    def test_direct_mode_no_players_returns_empty(self):
        game = _make_game(role=None, players=[])
        assert player_mentions(game) == ""


# ---------------------------------------------------------------------------
# build_notify_content
# ---------------------------------------------------------------------------


class TestBuildNotifyContent:
    def test_contains_mentions_name_and_message(self):
        game = _make_game(role="role_42", name="My Game", slug="my-game")
        content = build_notify_content(game, "Rendez-vous ce soir !")
        assert "<@&role_42>" in content
        assert "My Game" in content
        assert "Rendez-vous ce soir !" in content
        assert f"{Settings.QUESTMASTER_BASE_URL}/annonces/my-game/" in content

    def test_stays_short_around_the_message(self):
        """The wrapper text (everything but mentions and the GM's message) is minimal."""
        game = _make_game(role="role_42", name="My Game", slug="my-game")
        overhead = len(build_notify_content(game, ""))
        assert overhead < 150


# ---------------------------------------------------------------------------
# build_add_session_embed
# ---------------------------------------------------------------------------


class TestBuildAddSessionEmbed:
    def test_returns_game_channel(self):
        game = _make_game(channel="ch_add")
        _, channel_id = build_add_session_embed(game, start="lun 01/01", end="lun 01/01")
        assert channel_id == "ch_add"

    def test_embed_color_is_green(self):
        game = _make_game()
        embed, _ = build_add_session_embed(game, start="start", end="end")
        assert embed["color"] == EMBED_COLOR_GREEN

    def test_description_contains_dates(self):
        game = _make_game()
        embed, _ = build_add_session_embed(game, start="lun 01/01", end="mar 02/01")
        assert "lun 01/01" in embed["description"]
        assert "mar 02/01" in embed["description"]

    def test_description_contains_role_mention(self):
        game = _make_game(role="role_x")
        embed, _ = build_add_session_embed(game, start="s", end="e")
        assert "<@&role_x>" in embed["description"]


# ---------------------------------------------------------------------------
# build_session_reminder_embed
# ---------------------------------------------------------------------------


class TestBuildSessionReminderEmbed:
    def test_returns_game_channel(self):
        game = _make_game(channel="ch_reminder")
        _, channel_id = build_session_reminder_embed(game, start="lun 01/01", end="lun 01/01")
        assert channel_id == "ch_reminder"

    def test_embed_color_is_yellow(self):
        game = _make_game()
        embed, _ = build_session_reminder_embed(game, start="start", end="end")
        assert embed["color"] == EMBED_COLOR_YELLOW

    def test_description_contains_dates(self):
        game = _make_game()
        embed, _ = build_session_reminder_embed(game, start="lun 01/01", end="mar 02/01")
        assert "lun 01/01" in embed["description"]
        assert "mar 02/01" in embed["description"]

    def test_description_contains_role_mention(self):
        game = _make_game(role="role_x")
        embed, _ = build_session_reminder_embed(game, start="s", end="e")
        assert "<@&role_x>" in embed["description"]

    def test_description_mentions_horizon_hours(self):
        game = _make_game()
        embed, _ = build_session_reminder_embed(game, start="s", end="e")
        assert str(SESSION_REMINDER_HORIZON_HOURS) in embed["description"]


# ---------------------------------------------------------------------------
# build_edit_session_embed
# ---------------------------------------------------------------------------


class TestBuildEditSessionEmbed:
    def test_returns_game_channel(self):
        game = _make_game(channel="ch_edit")
        _, channel_id = build_edit_session_embed(game, start="new", old_start="old")
        assert channel_id == "ch_edit"

    def test_embed_color_is_yellow(self):
        game = _make_game()
        embed, _ = build_edit_session_embed(game, start="new", old_start="old")
        assert embed["color"] == EMBED_COLOR_YELLOW

    def test_description_contains_old_and_new(self):
        game = _make_game()
        embed, _ = build_edit_session_embed(game, start="mar 05/03", old_start="lun 04/03")
        assert "mar 05/03" in embed["description"]
        assert "lun 04/03" in embed["description"]

    def test_old_start_has_strikethrough(self):
        game = _make_game()
        embed, _ = build_edit_session_embed(game, start="new", old_start="old_date")
        assert "~~du old_date~~" in embed["description"]


# ---------------------------------------------------------------------------
# build_delete_session_embed
# ---------------------------------------------------------------------------


class TestBuildDeleteSessionEmbed:
    def test_returns_game_channel(self):
        game = _make_game(channel="ch_del")
        _, channel_id = build_delete_session_embed(game, start="s", end="e")
        assert channel_id == "ch_del"

    def test_embed_color_is_red(self):
        game = _make_game()
        embed, _ = build_delete_session_embed(game, start="s", end="e")
        assert embed["color"] == EMBED_COLOR_RED

    def test_description_contains_dates(self):
        game = _make_game()
        embed, _ = build_delete_session_embed(game, start="lun 01/01", end="mar 02/01")
        assert "lun 01/01" in embed["description"]
        assert "mar 02/01" in embed["description"]


# ---------------------------------------------------------------------------
# build_register_embed
# ---------------------------------------------------------------------------


class TestBuildRegisterEmbed:
    def test_returns_game_channel(self):
        game = _make_game(channel="ch_reg")
        _, channel_id = build_register_embed(game, player="player_1")
        assert channel_id == "ch_reg"

    def test_embed_color_is_blue(self):
        game = _make_game()
        embed, _ = build_register_embed(game, player="player_1")
        assert embed["color"] == EMBED_COLOR_BLUE

    def test_description_contains_player_mention(self):
        game = _make_game()
        embed, _ = build_register_embed(game, player="player_42")
        assert "<@player_42>" in embed["description"]

    def test_description_contains_welcome(self):
        game = _make_game()
        embed, _ = build_register_embed(game, player="p")
        assert ":wave:" in embed["description"]


# ---------------------------------------------------------------------------
# build_alert_embed
# ---------------------------------------------------------------------------


class TestBuildAlertEmbed:
    def test_returns_admin_channel(self, embed_app):
        with embed_app.app_context():
            game = _make_game()
            _, channel_id = build_alert_embed(game, player="p", alert_message="msg")
            assert channel_id == "test_admin_ch"

    def test_embed_color_is_red(self, embed_app):
        with embed_app.app_context():
            game = _make_game()
            embed, _ = build_alert_embed(game, player="p", alert_message="msg")
            assert embed["color"] == EMBED_COLOR_RED

    def test_description_contains_player_and_message(self, embed_app):
        with embed_app.app_context():
            game = _make_game()
            embed, _ = build_alert_embed(game, player="player_99", alert_message="Bad behavior")
            assert "<@player_99>" in embed["description"]
            assert "Bad behavior" in embed["description"]

    def test_reporter_role_sits_by_their_mention_not_in_a_field(self, embed_app):
        with embed_app.app_context():
            game = _make_game()
            context = {"role": "Joueur·euse", "target_id": "t", "target_role": "MJ"}
            embed, _ = build_alert_embed(
                game, player="p", alert_message="msg", alert_context=context
            )
            assert "**Signalement de <@p> (Joueur·euse) :**" in embed["description"]
            assert [f["name"] for f in embed["fields"]] == ["Personne concernée"]

    def test_description_contains_channel_link(self, embed_app):
        with embed_app.app_context():
            game = _make_game(channel="game_ch_100")
            embed, _ = build_alert_embed(game, player="p", alert_message="msg")
            assert "<#game_ch_100>" in embed["description"]

    def test_description_contains_game_url(self, embed_app):
        with embed_app.app_context():
            game = _make_game(slug="alert-game")
            embed, _ = build_alert_embed(game, player="p", alert_message="msg")
            assert f"{Settings.QUESTMASTER_BASE_URL}/annonces/alert-game" in embed["description"]


def test_the_longest_alert_fits_an_embed(db_session):
    from types import SimpleNamespace

    from config.constants import ALERT_MESSAGE_MAX_LENGTH
    from core.utils.game_embeds import build_alert_embed

    game = SimpleNamespace(slug="s" * 255, channel="9" * 20)
    embed, _ = build_alert_embed(
        game, player="9" * 20, alert_message="x" * ALERT_MESSAGE_MAX_LENGTH
    )
    assert len(embed["description"]) <= 4096
