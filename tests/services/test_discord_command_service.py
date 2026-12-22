"""Tests for DiscordCommandService (Discord slash-command dispatch)."""

from datetime import date, datetime, timezone
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest

from config.constants import (
    DISCORD_MESSAGE_MAX_LENGTH,
    DISCORD_RESUME_BUTTON_ID,
    INFRACTION_SEVERITY_NOTE,
    INFRACTION_SEVERITY_REMINDER,
    INFRACTION_SEVERITY_WARNING,
)
from core.exceptions import NotFoundError
from core.models import GameEvent, GameViewer, Infraction, Todo
from core.services.discord_command import (
    MSG_ALERT_BAD_TARGET,
    MSG_ALERT_SENT,
    MSG_ALERT_TOO_LONG,
    MSG_ALREADY_PUBLISHED,
    MSG_BAD_DATE_FORMAT,
    MSG_BAD_DAY_FORMAT,
    MSG_BAD_DURATION_FORMAT,
    MSG_BAD_MESSAGE_LINK,
    MSG_EMPTY_NOTIFICATION,
    MSG_EMPTY_REASON,
    MSG_GAME_CLOSED_OK,
    MSG_GAME_OPENED_OK,
    MSG_GAME_PUBLISHED,
    MSG_GM_CANNOT_REGISTER,
    MSG_GM_ROLE_ASKED,
    MSG_GM_ROLE_BOT,
    MSG_GM_ROLE_GIVEN,
    MSG_GM_ROLE_NOT_HERE,
    MSG_GM_ROLE_REFUSED,
    MSG_GM_ROLE_REFUSED_FOR,
    MSG_NO_AGENDA,
    MSG_NO_BADGES,
    MSG_NO_INFRACTIONS,
    MSG_NOT_A_CAMPAIGN,
    MSG_NOT_A_GAME_CHANNEL,
    MSG_NOT_A_HOST,
    MSG_NOT_A_PLAYER,
    MSG_NOT_ADMIN,
    MSG_NOT_CLOSED,
    MSG_NOT_GM,
    MSG_NOT_OPEN,
    MSG_NOT_PARTICIPANT,
    MSG_NOT_PAUSED,
    MSG_NOTIFICATION_NO_CHANNEL,
    MSG_NOTIFICATION_TOO_LONG,
    MSG_PAUSE_DATE_PAST,
    MSG_PAUSED,
    MSG_PLAYER_NOT_REGISTERED,
    MSG_PLAYER_REGISTERED,
    MSG_PLAYER_UNREGISTERED,
    MSG_PLAYERS_NOTIFIED,
    MSG_REGISTRATIONS_CLOSED,
    MSG_RESUMED,
    MSG_SESSION_ADDED,
    MSG_SESSION_CONFLICT,
    MSG_SESSION_DELETED,
    MSG_SESSION_EDITED,
    MSG_SESSION_NOT_FOUND,
    MSG_TODO_CREATED,
    MSG_TODO_INVALID,
    MSG_UNKNOWN_ARTICLE,
    MSG_UNKNOWN_COMMAND,
    MSG_WELCOME_BOT,
    MSG_WELCOME_NO_HELPLINE,
    MSG_WELCOME_NOT_HERE,
    MSG_WELCOME_NOTHING_POSTED,
    MSG_WELCOME_SELF,
    DiscordCommandService,
)
from core.services.discord_outbox import DiscordOutboxService
from core.services.game import GameService
from core.services.game_session import GameSessionService
from core.services.moderation import ModerationService
from core.services.setting import SettingsService
from core.services.user import UserService
from core.utils.timezone import format_human, to_utc
from tests.factories import GameFactory, GameSessionFactory, UserFactory


def _make_user(user_id, is_admin=False):
    """Build a lightweight stand-in for a resolved User (no Discord lookups)."""
    user = Mock()
    user.id = user_id
    user.is_admin = is_admin
    return user


def _payload(name, channel_id, user_id="42", options=None):
    """Build a minimal APPLICATION_COMMAND interaction payload."""
    return {
        "type": 2,
        "token": "interaction-token",
        "channel_id": channel_id,
        "member": {"user": {"id": user_id, "username": "tester", "global_name": "Tester"}},
        "data": {"name": name, "options": options or []},
    }


def _last_report(db_session):
    """The admins' task the last report became, if any."""
    return db_session.query(Todo).filter_by(source="report").order_by(Todo.id.desc()).first()


def _opt(name, value):
    return {"name": name, "type": 3, "value": value}


@pytest.fixture
def command_service(mock_discord):
    """DiscordCommandService with mocked Discord + user services."""
    return DiscordCommandService(
        game_service=GameService(discord_service=mock_discord),
        session_service=GameSessionService(
            outbox=DiscordOutboxService(discord_service=mock_discord)
        ),
        discord_service=mock_discord,
        user_service=Mock(spec=UserService),
    )


@pytest.fixture
def channel_game(db_session, admin_user, default_system):
    """An open game bound to a Discord channel."""
    return GameFactory(
        db_session,
        gm_id=admin_user.id,
        system_id=default_system.id,
        status="open",
        channel=str(uuid4().int)[:18],
    )


def _resolve_as(command_service, user):
    """Make the command service resolve the interaction caller as ``user``."""
    command_service.users.get_or_create.return_value = (user, False)


class TestInlineInfo:
    def test_info_returns_game_summary(self, db_session, command_service, channel_game):
        content = command_service.handle_inline(_payload("info", channel_game.channel))
        assert channel_game.name in content
        assert f"/annonces/{channel_game.slug}/" in content
        assert "Joueur·euses : aucun·e" in content
        assert "Prochaine session : aucune" in content
        assert "Statut : ouverte" in content

    def test_info_shows_role_and_players(
        self, db_session, command_service, channel_game, regular_user
    ):
        # Role mode: the role mention replaces the player list.
        channel_game.role = "555000111222333444"
        channel_game.players.append(regular_user)
        db_session.flush()

        content = command_service.handle_inline(_payload("info", channel_game.channel))
        assert "Rôle : <@&555000111222333444>" in content
        assert "Joueur·euses" not in content

        # Direct-permission mode (no role): players are listed individually.
        channel_game.role = None
        db_session.flush()

        content = command_service.handle_inline(_payload("info", channel_game.channel))
        assert f"Joueur·euses : <@{regular_user.id}>" in content

    def test_info_shows_next_session(self, db_session, command_service, channel_game):
        GameSessionFactory(
            db_session,
            game_id=channel_game.id,
            start=datetime(2030, 9, 1, 20, 0),
            end=datetime(2030, 9, 1, 23, 0),
        )
        content = command_service.handle_inline(_payload("info", channel_game.channel))
        assert "Prochaine session :" in content
        assert "Prochaine session : aucune" not in content

    def test_info_in_non_game_channel_returns_notice(self, db_session, command_service):
        content = command_service.handle_inline(_payload("info", "000000000000000000"))
        assert content == MSG_NOT_A_GAME_CHANNEL

    def test_is_inline(self, command_service):
        assert command_service.is_inline(_payload("info", "1"))
        assert not command_service.is_inline(_payload("signaler", "1"))


class TestSignaler:
    def test_signaler_sends_alert_and_logs_event(
        self, db_session, command_service, channel_game, mock_discord
    ):
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "signaler", channel_game.channel, options=[_opt("message", "Au secours")]
        )

        content = command_service._execute(payload)

        assert content == MSG_ALERT_SENT
        todo = _last_report(db_session)
        assert (todo.title, todo.created_by_id) == ("Signalement", channel_game.gm_id)
        assert todo.body.startswith("Au secours\n")
        events = (
            db_session.query(GameEvent).filter_by(game_id=channel_game.id, action="alert").all()
        )
        assert len(events) == 1

    @pytest.mark.parametrize("in_game", [True, False])
    def test_signaler_too_long_is_refused_before_the_rate_limit(
        self, db_session, command_service, channel_game, mock_discord, in_game
    ):
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        channel = channel_game.channel if in_game else "000000000000000000"
        payload = _payload("signaler", channel, options=[_opt("message", "x" * 3501)])

        before = _last_report(db_session)

        with patch.object(command_service.rate_limits, "hit") as hit:
            assert command_service._execute(payload) == MSG_ALERT_TOO_LONG

        hit.assert_not_called()
        assert _last_report(db_session) is before

    def test_signaler_non_participant_is_refused(
        self, db_session, command_service, channel_game, mock_discord
    ):
        _resolve_as(command_service, _make_user("999999999999999999"))
        payload = _payload("signaler", channel_game.channel, options=[_opt("message", "x")])
        before = _last_report(db_session)

        content = command_service._execute(payload)

        assert content == MSG_NOT_PARTICIPANT
        assert _last_report(db_session) is before

    def test_signaler_registered_player_is_allowed(
        self, db_session, command_service, channel_game, regular_user, mock_discord
    ):
        channel_game.players.append(regular_user)
        db_session.flush()
        _resolve_as(command_service, _make_user(regular_user.id))
        payload = _payload("signaler", channel_game.channel, options=[_opt("message", "x")])

        assert command_service._execute(payload) == MSG_ALERT_SENT
        assert _last_report(db_session).created_by_id == regular_user.id

    def test_signaler_outside_game_channel_sends_general_alert(
        self, db_session, command_service, regular_user
    ):
        _resolve_as(command_service, regular_user)
        payload = _payload(
            "signaler", "000000000000000000", options=[_opt("message", "Souci général")]
        )

        assert command_service._execute(payload) == MSG_ALERT_SENT
        todo = _last_report(db_session)
        assert (todo.body, todo.created_by_id) == ("Souci général", regular_user.id)

    def test_signaler_with_reason_person_and_session(
        self, db_session, command_service, channel_game, regular_user, mock_discord
    ):
        channel_game.players.append(regular_user)
        session = GameSessionFactory(
            db_session,
            game_id=channel_game.id,
            start=datetime(2030, 9, 1, 20, 0),
            end=datetime(2030, 9, 1, 23, 0),
        )
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        options = [
            _opt("message", "Pas venu·e"),
            _opt("motif", "absence"),
            _opt("personne", regular_user.id),
            _opt("session", "01/09/2030 20:00"),
        ]

        assert (
            command_service._execute(_payload("signaler", channel_game.channel, options=options))
            == MSG_ALERT_SENT
        )

        todo = _last_report(db_session)
        assert todo.title == "Signalement : Absence sans prévenir"
        assert f"Personne concernée : {regular_user.name} (Joueur·euse)" in todo.body
        assert f"Session concernée : {format_human(session.start)}" in todo.body

    @pytest.mark.parametrize(
        ("option", "reply"),
        [
            (_opt("personne", "999999999999999999"), MSG_ALERT_BAD_TARGET),
            (_opt("session", "02/09/2030 20:00"), MSG_SESSION_NOT_FOUND),
            (_opt("session", "demain"), MSG_BAD_DATE_FORMAT),
        ],
    )
    def test_signaler_refuses_a_person_or_session_not_the_games(
        self, db_session, command_service, channel_game, mock_discord, option, reply
    ):
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        options = [_opt("message", "x"), option]
        before = _last_report(db_session)

        assert (
            command_service._execute(_payload("signaler", channel_game.channel, options=options))
            == reply
        )
        assert _last_report(db_session) is before

    def test_signaler_outside_a_game_carries_reason_and_person(
        self, db_session, command_service, regular_user
    ):
        _resolve_as(command_service, regular_user)
        options = [
            _opt("message", "Propos déplacés"),
            _opt("motif", "behaviour"),
            _opt("personne", "77"),
        ]

        assert (
            command_service._execute(_payload("signaler", "000000000000000000", options=options))
            == MSG_ALERT_SENT
        )

        todo = _last_report(db_session)
        assert todo.title == "Signalement : Comportement inapproprié"
        # They have no account: named by their id, with nothing to open.
        assert "Personne concernée : Ancien membre (77)" in todo.body
        assert todo.links == []

    def test_unknown_channel_returns_notice(self, db_session, command_service):
        _resolve_as(command_service, _make_user("42"))
        payload = _payload("notifier", "000000000000000000", options=[_opt("message", "x")])
        assert command_service._execute(payload) == MSG_NOT_A_GAME_CHANNEL


class TestNotifier:
    def test_notifier_delegates_to_notify_players(
        self, db_session, command_service, channel_game, regular_user
    ):
        channel_game.players.append(regular_user)
        db_session.flush()
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "notifier", channel_game.channel, options=[_opt("message", "Session demain !")]
        )

        assert command_service._execute(payload) == MSG_PLAYERS_NOTIFIED

    def test_notifier_empty_message_returns_french_error(
        self, db_session, command_service, channel_game
    ):
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload("notifier", channel_game.channel, options=[_opt("message", "  ")])

        assert command_service._execute(payload) == MSG_EMPTY_NOTIFICATION

    def test_notifier_non_gm_is_refused(self, db_session, command_service, channel_game):
        _resolve_as(command_service, _make_user("999999999999999999"))
        payload = _payload("notifier", channel_game.channel, options=[_opt("message", "x")])

        assert command_service._execute(payload) == MSG_NOT_GM

    def test_notifier_too_long_message_returns_specific_error(
        self, db_session, command_service, channel_game
    ):
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload("notifier", channel_game.channel, options=[_opt("message", "x" * 2000)])

        assert command_service._execute(payload) == MSG_NOTIFICATION_TOO_LONG

    def test_notifier_no_channel_returns_specific_error(
        self, db_session, command_service, channel_game
    ):
        """Calling the handler directly with a channel-less game.

        This state can't be reached through ``_execute`` (routing itself
        resolves the game by its Discord channel, so a game with no channel
        is never found), but the handler's field-based branching should
        still return the right message if it were ever called this way.
        """
        channel_game.channel = None
        user = _make_user(channel_game.gm_id)

        assert (
            command_service._handle_notify(
                channel_game, user, {"data": {"options": [_opt("message", "x")]}}
            )
            == MSG_NOTIFICATION_NO_CHANNEL
        )


class TestAjouterSession:
    def test_add_session_happy_path(self, db_session, command_service, channel_game, mock_discord):
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "ajouter-session",
            channel_game.channel,
            options=[_opt("debut", "01/09/2030 20:00"), _opt("fin", "01/09/2030 23:00")],
        )

        content = command_service._execute(payload)

        assert content == MSG_SESSION_ADDED
        assert len(channel_game.sessions) == 1
        assert channel_game.sessions[0].start == to_utc(datetime(2030, 9, 1, 20, 0))
        command_service.sessions.outbox.drain()
        mock_discord.send_game_embed.assert_called_once()
        assert mock_discord.send_game_embed.call_args.kwargs["embed_type"] == "add-session"

    def test_add_session_with_duration(self, db_session, command_service, channel_game):
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "ajouter-session",
            channel_game.channel,
            options=[_opt("debut", "01/09/2030 20:00"), _opt("duree", "2h30")],
        )

        assert command_service._execute(payload) == MSG_SESSION_ADDED
        assert channel_game.sessions[0].end == to_utc(datetime(2030, 9, 1, 22, 30))

    def test_add_session_defaults_to_game_session_length(
        self, db_session, command_service, channel_game
    ):
        # GameFactory sets session_length to 3.0 hours
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "ajouter-session",
            channel_game.channel,
            options=[_opt("debut", "01/09/2030 20:00")],
        )

        assert command_service._execute(payload) == MSG_SESSION_ADDED
        assert channel_game.sessions[0].end == to_utc(datetime(2030, 9, 1, 23, 0))

    def test_add_session_bad_duration_returns_format_error(
        self, db_session, command_service, channel_game
    ):
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "ajouter-session",
            channel_game.channel,
            options=[_opt("debut", "01/09/2030 20:00"), _opt("duree", "beaucoup")],
        )

        assert command_service._execute(payload) == MSG_BAD_DURATION_FORMAT
        assert len(channel_game.sessions) == 0

    def test_add_session_bad_date_returns_format_error(
        self, db_session, command_service, channel_game
    ):
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "ajouter-session",
            channel_game.channel,
            options=[_opt("debut", "pas-une-date"), _opt("fin", "01/09/2030 23:00")],
        )

        assert command_service._execute(payload) == MSG_BAD_DATE_FORMAT
        assert len(channel_game.sessions) == 0

    def test_add_session_conflict_returns_french_message(
        self, db_session, command_service, channel_game
    ):
        GameSessionFactory(
            db_session,
            game_id=channel_game.id,
            start=datetime(2030, 9, 1, 20, 0),
            end=datetime(2030, 9, 1, 23, 0),
        )
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "ajouter-session",
            channel_game.channel,
            options=[_opt("debut", "01/09/2030 21:00"), _opt("fin", "01/09/2030 22:00")],
        )

        assert command_service._execute(payload) == MSG_SESSION_CONFLICT

    def test_add_session_non_gm_is_refused(self, db_session, command_service, channel_game):
        _resolve_as(command_service, _make_user("999999999999999999"))
        payload = _payload(
            "ajouter-session",
            channel_game.channel,
            options=[_opt("debut", "01/09/2030 20:00"), _opt("fin", "01/09/2030 23:00")],
        )

        assert command_service._execute(payload) == MSG_NOT_GM


class TestEditerSession:
    def test_edit_session_happy_path(
        self, db_session, command_service, channel_game, mock_discord
    ):
        session = GameSessionFactory(
            db_session,
            game_id=channel_game.id,
            start=datetime(2030, 9, 1, 20, 0),
            end=datetime(2030, 9, 1, 23, 0),
        )
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "editer-session",
            channel_game.channel,
            options=[
                _opt("debut", "01/09/2030 20:00"),
                _opt("nouveau_debut", "02/09/2030 20:00"),
                _opt("nouvelle_fin", "02/09/2030 23:00"),
            ],
        )

        content = command_service._execute(payload)

        assert content == MSG_SESSION_EDITED
        assert session.start == to_utc(datetime(2030, 9, 2, 20, 0))
        assert session.end == to_utc(datetime(2030, 9, 2, 23, 0))
        command_service.sessions.outbox.drain()
        mock_discord.send_game_embed.assert_called_once()
        assert mock_discord.send_game_embed.call_args.kwargs["embed_type"] == "edit-session"

    def test_edit_session_keeps_current_duration_by_default(
        self, db_session, command_service, channel_game
    ):
        session = GameSessionFactory(
            db_session,
            game_id=channel_game.id,
            start=datetime(2030, 9, 1, 20, 0),
            end=datetime(2030, 9, 1, 23, 0),
        )
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "editer-session",
            channel_game.channel,
            options=[
                _opt("debut", "01/09/2030 20:00"),
                _opt("nouveau_debut", "02/09/2030 19:00"),
            ],
        )

        assert command_service._execute(payload) == MSG_SESSION_EDITED
        assert session.start == to_utc(datetime(2030, 9, 2, 19, 0))
        # The 3-hour duration is preserved
        assert session.end == to_utc(datetime(2030, 9, 2, 22, 0))

    def test_edit_session_with_duration(self, db_session, command_service, channel_game):
        session = GameSessionFactory(
            db_session,
            game_id=channel_game.id,
            start=datetime(2030, 9, 1, 20, 0),
            end=datetime(2030, 9, 1, 23, 0),
        )
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "editer-session",
            channel_game.channel,
            options=[
                _opt("debut", "01/09/2030 20:00"),
                _opt("nouveau_debut", "02/09/2030 19:00"),
                _opt("duree", "4h"),
            ],
        )

        assert command_service._execute(payload) == MSG_SESSION_EDITED
        assert session.end == to_utc(datetime(2030, 9, 2, 23, 0))

    def test_edit_session_unknown_start_returns_not_found(
        self, db_session, command_service, channel_game
    ):
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "editer-session",
            channel_game.channel,
            options=[
                _opt("debut", "01/09/2030 20:00"),
                _opt("nouveau_debut", "02/09/2030 20:00"),
                _opt("nouvelle_fin", "02/09/2030 23:00"),
            ],
        )

        assert command_service._execute(payload) == MSG_SESSION_NOT_FOUND


class TestSupprimerSession:
    def test_delete_session_happy_path(
        self, db_session, command_service, channel_game, mock_discord
    ):
        GameSessionFactory(
            db_session,
            game_id=channel_game.id,
            start=datetime(2030, 9, 1, 20, 0),
            end=datetime(2030, 9, 1, 23, 0),
        )
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "supprimer-session",
            channel_game.channel,
            options=[_opt("debut", "01/09/2030 20:00")],
        )

        content = command_service._execute(payload)

        assert content == MSG_SESSION_DELETED
        assert len(channel_game.sessions) == 0
        command_service.sessions.outbox.drain()
        mock_discord.send_game_embed.assert_called_once()
        assert mock_discord.send_game_embed.call_args.kwargs["embed_type"] == "del-session"

    def test_delete_session_unknown_start_returns_not_found(
        self, db_session, command_service, channel_game, mock_discord
    ):
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "supprimer-session",
            channel_game.channel,
            options=[_opt("debut", "01/09/2030 20:00")],
        )

        assert command_service._execute(payload) == MSG_SESSION_NOT_FOUND
        mock_discord.send_game_embed.assert_not_called()


class TestInscrireDesinscrire:
    def test_inscrire_registers_target_player(
        self, db_session, command_service, channel_game, regular_user
    ):
        target = _make_user(regular_user.id)
        target.is_player = True
        command_service.users.get_or_create.side_effect = [
            (_make_user(channel_game.gm_id), False),  # caller
            (target, False),  # membre option
        ]
        payload = _payload(
            "inscrire", channel_game.channel, options=[_opt("membre", regular_user.id)]
        )

        assert command_service._execute(payload) == MSG_PLAYER_REGISTERED
        assert any(p.id == regular_user.id for p in channel_game.players)

    def test_inscrire_refuses_non_player_target(
        self, db_session, command_service, channel_game, regular_user, mock_discord_lookups
    ):
        # The target's roles are resolved by GameService.add_player (real user service).
        mock_discord_lookups[regular_user.id] = []
        command_service.users.get_or_create.side_effect = [
            (_make_user(channel_game.gm_id), False),
        ]
        payload = _payload(
            "inscrire", channel_game.channel, options=[_opt("membre", regular_user.id)]
        )

        assert command_service._execute(payload) == MSG_NOT_A_PLAYER
        assert len(channel_game.players) == 0

    def test_inscrire_refuses_gm_as_target(self, db_session, command_service, channel_game):
        target = _make_user(channel_game.gm_id)
        command_service.users.get_or_create.side_effect = [
            (_make_user(channel_game.gm_id), False),
            (target, False),
        ]
        payload = _payload(
            "inscrire", channel_game.channel, options=[_opt("membre", channel_game.gm_id)]
        )

        assert command_service._execute(payload) == MSG_GM_CANNOT_REGISTER

    def test_inscrire_non_gm_is_refused(self, db_session, command_service, channel_game):
        _resolve_as(command_service, _make_user("999999999999999999"))
        payload = _payload("inscrire", channel_game.channel, options=[_opt("membre", "42")])

        assert command_service._execute(payload) == MSG_NOT_GM

    def test_desinscrire_removes_registered_player(
        self, db_session, command_service, channel_game, regular_user
    ):
        channel_game.players.append(regular_user)
        db_session.flush()
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "desinscrire", channel_game.channel, options=[_opt("membre", regular_user.id)]
        )

        assert command_service._execute(payload) == MSG_PLAYER_UNREGISTERED
        assert all(p.id != regular_user.id for p in channel_game.players)

    def test_desinscrire_unregistered_target_returns_notice(
        self, db_session, command_service, channel_game, regular_user
    ):
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        payload = _payload(
            "desinscrire", channel_game.channel, options=[_opt("membre", regular_user.id)]
        )

        assert command_service._execute(payload) == MSG_PLAYER_NOT_REGISTERED


class TestStatusCommands:
    def test_ouvrir_reopens_closed_game(self, db_session, command_service, channel_game):
        channel_game.status = "closed"
        db_session.flush()
        _resolve_as(command_service, _make_user(channel_game.gm_id))

        assert command_service._execute(_payload("ouvrir", channel_game.channel)) == (
            MSG_GAME_OPENED_OK
        )
        assert channel_game.status == "open"

    def test_ouvrir_on_open_game_returns_notice(self, db_session, command_service, channel_game):
        _resolve_as(command_service, _make_user(channel_game.gm_id))

        assert command_service._execute(_payload("ouvrir", channel_game.channel)) == (
            MSG_NOT_CLOSED
        )

    def test_fermer_closes_open_game(self, db_session, command_service, channel_game):
        _resolve_as(command_service, _make_user(channel_game.gm_id))

        assert command_service._execute(_payload("fermer", channel_game.channel)) == (
            MSG_GAME_CLOSED_OK
        )
        assert channel_game.status == "closed"

    def test_fermer_on_closed_game_returns_notice(self, db_session, command_service, channel_game):
        channel_game.status = "closed"
        db_session.flush()
        _resolve_as(command_service, _make_user(channel_game.gm_id))

        assert command_service._execute(_payload("fermer", channel_game.channel)) == (MSG_NOT_OPEN)

    def test_fermer_non_gm_is_refused(self, db_session, command_service, channel_game):
        _resolve_as(command_service, _make_user("999999999999999999"))

        assert command_service._execute(_payload("fermer", channel_game.channel)) == MSG_NOT_GM


class TestPublier:
    def test_publier_publishes_unpublished_game(
        self, db_session, command_service, channel_game, mock_discord
    ):
        # Opened silently, then reopened: channel exists, no announcement yet.
        channel_game.status = "open"
        channel_game.msg_id = None
        channel_game.date = datetime(2030, 9, 1, 20, 0, tzinfo=timezone.utc)
        db_session.flush()
        _resolve_as(command_service, _make_user(channel_game.gm_id))

        assert command_service._execute(_payload("publier", channel_game.channel)) == (
            MSG_GAME_PUBLISHED
        )
        assert channel_game.status == "open"
        assert channel_game.msg_id is None  # posted by the outbox
        command_service.games.outbox.drain()
        assert channel_game.msg_id == "mock_msg_id"
        # The channel exists already: only the announcement is posted.
        mock_discord.create_channel.assert_not_called()
        assert mock_discord.send_game_embed.call_args.kwargs["embed_type"] == "annonce"

    def test_publier_refuses_closed_registrations(self, db_session, command_service, channel_game):
        channel_game.status = "closed"
        channel_game.msg_id = None
        db_session.flush()
        _resolve_as(command_service, _make_user(channel_game.gm_id))

        assert command_service._execute(_payload("publier", channel_game.channel)) == (
            MSG_REGISTRATIONS_CLOSED
        )
        assert channel_game.status == "closed"

    def test_publier_asks_for_the_gms_rules(
        self, db_session, command_service, channel_game, published_rules
    ):
        published_rules.create("gm", {"title": "Préparer", "body_md": "Préparez."})
        published_rules.publish("gm", None)
        channel_game.status = "open"
        channel_game.msg_id = None
        db_session.flush()
        _resolve_as(command_service, _make_user(channel_game.gm_id))

        reply = command_service._execute(_payload("publier", channel_game.channel))

        assert reply.startswith("Le ou la MJ de la partie doit d'abord accepter")
        assert reply.endswith("/reglement/mj/")

    def test_publier_already_published_returns_notice(
        self, db_session, command_service, channel_game
    ):
        channel_game.msg_id = "123456789"
        db_session.flush()
        _resolve_as(command_service, _make_user(channel_game.gm_id))

        assert command_service._execute(_payload("publier", channel_game.channel)) == (
            MSG_ALREADY_PUBLISHED
        )

    def test_publier_non_gm_is_refused(self, db_session, command_service, channel_game):
        _resolve_as(command_service, _make_user("999999999999999999"))

        assert command_service._execute(_payload("publier", channel_game.channel)) == MSG_NOT_GM


class TestBadges:
    def test_badges_lists_target_member_trophies(self, db_session, command_service):
        member = _make_user("777")
        member.name = "Riri"
        member.trophy_summary = [
            {"name": "Badge OS", "icon": None, "quantity": 3},
            {"name": "Badge Campagne", "icon": None, "quantity": 1},
        ]
        command_service.users.get_by_id.return_value = member
        payload = _payload("badges", "000000000000000000", options=[_opt("membre", "777")])

        content = command_service.handle_inline(payload)

        command_service.users.get_by_id.assert_called_once_with("777")
        assert "Riri" in content
        assert "Badge OS ×3" in content
        assert "Badge Campagne ×1" in content

    def test_badges_defaults_to_caller(self, db_session, command_service):
        member = _make_user("42")
        member.name = "Tester"
        member.trophy_summary = [{"name": "Badge OS", "icon": None, "quantity": 1}]
        command_service.users.get_by_id.return_value = member

        content = command_service.handle_inline(_payload("badges", "000000000000000000"))

        command_service.users.get_by_id.assert_called_once_with("42")
        assert "Badge OS ×1" in content

    def test_badges_unknown_or_trophyless_member_returns_notice(self, db_session, command_service):
        command_service.users.get_by_id.side_effect = NotFoundError(
            "User not found", resource_type="User", resource_id="777"
        )
        payload = _payload("badges", "000000000000000000", options=[_opt("membre", "777")])

        assert command_service.handle_inline(payload) == MSG_NO_BADGES

    def test_badges_is_inline(self, command_service):
        assert command_service.is_inline(_payload("badges", "1"))


class TestMonAgenda:
    def test_lists_upcoming_sessions_across_roles(
        self, db_session, command_service, default_system
    ):
        user = UserFactory(db_session)
        other_gm = UserFactory(db_session)

        gm_game = GameFactory(
            db_session, gm_id=user.id, system_id=default_system.id, status="open"
        )
        GameSessionFactory(
            db_session,
            game_id=gm_game.id,
            start=datetime(2030, 1, 1, 20, 0),
            end=datetime(2030, 1, 1, 23, 0),
        )

        watched_game = GameFactory(
            db_session,
            gm_id=other_gm.id,
            system_id=default_system.id,
            status="open",
            open_to_viewers=True,
        )
        GameSessionFactory(
            db_session,
            game_id=watched_game.id,
            start=datetime(2030, 2, 1, 20, 0),
            end=datetime(2030, 2, 1, 23, 0),
        )
        db_session.add(GameViewer(game_id=watched_game.id, user_id=user.id))
        db_session.flush()

        payload = _payload("mon-agenda", "000000000000000000", user_id=user.id)
        content = command_service.handle_inline(payload)

        assert "Vos prochaines sessions" in content
        assert gm_game.name in content
        assert watched_game.name in content
        assert "(MJ)" in content
        assert "(Spectateur)" in content

    def test_no_upcoming_sessions_returns_notice(self, db_session, command_service):
        payload = _payload("mon-agenda", "000000000000000000", user_id="999999999999999999")
        assert command_service.handle_inline(payload) == MSG_NO_AGENDA

    def test_is_inline(self, command_service):
        assert command_service.is_inline(_payload("mon-agenda", "1"))


class TestAvertir:
    def test_avertir_records_infraction(
        self, db_session, command_service, admin_user, regular_user
    ):
        command_service.users.get_or_create.side_effect = [
            (_make_user(admin_user.id, is_admin=True), False),  # caller
            (_make_user(regular_user.id), False),  # membre option
        ]
        payload = _payload(
            "avertir",
            "000000000000000000",
            options=[_opt("membre", regular_user.id), _opt("raison", "Spam dans #général")],
        )

        content = command_service._execute(payload)

        assert "Infraction enregistrée" in content
        assert f"<@{regular_user.id}>" in content
        assert "Rappel à l'ordre" in content
        infraction = db_session.query(Infraction).filter_by(user_id=regular_user.id).one()
        assert infraction.reason == "Spam dans #général"
        assert infraction.severity == INFRACTION_SEVERITY_REMINDER
        assert infraction.admin_id == admin_user.id

    def test_avertir_with_all_options(
        self, db_session, command_service, admin_user, regular_user, published_rules
    ):
        command_service.users.get_or_create.side_effect = [
            (_make_user(admin_user.id, is_admin=True), False),
            (_make_user(regular_user.id), False),
        ]
        respect = published_rules.draft("general").articles[0]
        payload = _payload(
            "avertir",
            "000000000000000000",
            options=[
                _opt("membre", regular_user.id),
                _opt("raison", "Récidive"),
                _opt("gravite", INFRACTION_SEVERITY_WARNING),
                {"name": "article", "type": 4, "value": respect.id},
                _opt("lien", "https://discord.com/channels/1/2/3"),
            ],
        )

        content = command_service._execute(payload)

        assert "Avertissement" in content
        infraction = db_session.query(Infraction).filter_by(user_id=regular_user.id).one()
        assert infraction.severity == INFRACTION_SEVERITY_WARNING
        assert infraction.rule_article_id == respect.id
        assert infraction.message_link == "https://discord.com/channels/1/2/3"

    def test_avertir_names_a_breach_and_says_what_the_table_plans(
        self, db_session, command_service, admin_user, regular_user, published_rules
    ):
        respect = published_rules.draft("general").articles[0]
        published_rules.update(
            respect.id,
            {"breaches": [{"label": "Débat houleux", "steps": [{"level": "reminder"}]}]},
        )
        published_rules.publish("general", None)
        debate = respect.breaches[0]["id"]
        for _ in range(2):
            command_service.users.get_or_create.side_effect = [
                (_make_user(admin_user.id, is_admin=True), False),
                (_make_user(regular_user.id), False),
            ]
            payload = _payload(
                "avertir",
                "000000000000000000",
                options=[
                    _opt("membre", regular_user.id),
                    _opt("raison", "Ton"),
                    {"name": "article", "type": 3, "value": f"{respect.id}:{debate}"},
                ],
            )
            content = command_service._execute(payload)

        assert "c'est la 2e fois pour ce manquement, il prévoit **Rappel à l'ordre**" in content
        assert "Avertissements reçus avant celui-ci : 0." in content
        infraction = db_session.query(Infraction).filter_by(user_id=regular_user.id).first()
        assert (infraction.rule_article_id, infraction.rule_breach_id) == (respect.id, debate)
        assert "Article 1 – Respect — Débat houleux — Ton" in (
            command_service._format_infraction(infraction)
        )

    def test_avertir_refuses_an_article_out_of_force(
        self, db_session, command_service, admin_user, regular_user, published_rules
    ):
        command_service.users.get_or_create.side_effect = [
            (_make_user(admin_user.id, is_admin=True), False),
            (_make_user(regular_user.id), False),
        ]
        payload = _payload(
            "avertir",
            "000000000000000000",
            options=[
                _opt("membre", regular_user.id),
                _opt("raison", "Spam"),
                {"name": "article", "type": 4, "value": 999999},
            ],
        )

        assert command_service._execute(payload) == MSG_UNKNOWN_ARTICLE
        assert db_session.query(Infraction).filter_by(user_id=regular_user.id).count() == 0

    def test_avertir_note(self, db_session, command_service, admin_user, regular_user):
        command_service.users.get_or_create.side_effect = [
            (_make_user(admin_user.id, is_admin=True), False),
            (_make_user(regular_user.id), False),
        ]
        payload = _payload(
            "avertir",
            "000000000000000000",
            options=[
                _opt("membre", regular_user.id),
                _opt("raison", "Ton un peu sec, rien de grave"),
                _opt("gravite", INFRACTION_SEVERITY_NOTE),
            ],
        )

        content = command_service._execute(payload)

        assert content.startswith("Note enregistrée")
        infraction = db_session.query(Infraction).filter_by(user_id=regular_user.id).one()
        assert infraction.severity == INFRACTION_SEVERITY_NOTE

    def test_avertir_blank_reason_returns_french_error(
        self, db_session, command_service, admin_user, regular_user
    ):
        command_service.users.get_or_create.side_effect = [
            (_make_user(admin_user.id, is_admin=True), False),
            (_make_user(regular_user.id), False),
        ]
        payload = _payload(
            "avertir",
            "000000000000000000",
            options=[_opt("membre", regular_user.id), _opt("raison", "   ")],
        )

        assert command_service._execute(payload) == MSG_EMPTY_REASON
        assert db_session.query(Infraction).filter_by(user_id=regular_user.id).count() == 0

    def test_avertir_refuses_a_link_that_is_not_https(
        self, db_session, command_service, admin_user, regular_user
    ):
        command_service.users.get_or_create.side_effect = [
            (_make_user(admin_user.id, is_admin=True), False),
            (_make_user(regular_user.id), False),
        ]
        payload = _payload(
            "avertir",
            "000000000000000000",
            options=[
                _opt("membre", regular_user.id),
                _opt("raison", "Spam"),
                _opt("lien", "javascript:alert(1)"),
            ],
        )

        assert command_service._execute(payload) == MSG_BAD_MESSAGE_LINK
        assert db_session.query(Infraction).filter_by(user_id=regular_user.id).count() == 0

    def test_avertir_non_admin_is_refused(self, db_session, command_service, regular_user):
        _resolve_as(command_service, _make_user(regular_user.id, is_admin=False))
        payload = _payload(
            "avertir",
            "000000000000000000",
            options=[_opt("membre", "42"), _opt("raison", "x")],
        )

        assert command_service._execute(payload) == MSG_NOT_ADMIN
        assert db_session.query(Infraction).filter_by(user_id="42").count() == 0


class TestInfractions:
    def test_infractions_lists_member_history_newest_first(
        self, db_session, command_service, admin_user, regular_user
    ):
        db_session.add(
            Infraction(
                user_id=regular_user.id,
                reason="Spam",
                severity=INFRACTION_SEVERITY_WARNING,
                rule_article="Article 3",
                message_link="https://discord.com/channels/1/2/3",
                admin_id=admin_user.id,
                created_at=datetime(2026, 1, 1, 12, 0),
            )
        )
        db_session.add(
            Infraction(
                user_id=regular_user.id,
                reason="Flood",
                created_at=datetime(2026, 2, 1, 12, 0),
            )
        )
        db_session.flush()
        _resolve_as(command_service, _make_user(admin_user.id, is_admin=True))
        payload = _payload(
            "infractions", "000000000000000000", options=[_opt("membre", regular_user.id)]
        )

        content = command_service._execute(payload)

        assert f"**Infractions de <@{regular_user.id}>** (2)" in content
        assert "01/01/2026 — Avertissement — Article 3 — Spam" in content
        assert f"par <@{admin_user.id}>" in content
        assert "(https://discord.com/channels/1/2/3)" in content
        # Newest first
        assert content.index("Flood") < content.index("Spam")

    def test_infractions_name_the_article_as_it_read(
        self, db_session, command_service, admin_user, regular_user, published_rules
    ):
        respect, punctuality = published_rules.draft("general").articles
        ModerationService(rules_service=published_rules).create(
            regular_user.id, {"reason": "Retard", "rule_article_id": punctuality.id}
        )
        published_rules.reorder("general", [punctuality.id, respect.id])
        published_rules.publish("general", None)
        _resolve_as(command_service, _make_user(admin_user.id, is_admin=True))
        payload = _payload(
            "infractions", "000000000000000000", options=[_opt("membre", regular_user.id)]
        )

        assert "Rappel à l'ordre — Article 2 – Ponctualité — Retard" in (
            command_service._execute(payload)
        )

    def test_infractions_without_history_returns_notice(
        self, db_session, command_service, admin_user, regular_user
    ):
        _resolve_as(command_service, _make_user(admin_user.id, is_admin=True))
        payload = _payload(
            "infractions", "000000000000000000", options=[_opt("membre", regular_user.id)]
        )

        assert command_service._execute(payload) == MSG_NO_INFRACTIONS

    def test_infractions_non_admin_is_refused(self, db_session, command_service, regular_user):
        _resolve_as(command_service, _make_user(regular_user.id, is_admin=False))
        payload = _payload("infractions", "000000000000000000", options=[_opt("membre", "42")])

        assert command_service._execute(payload) == MSG_NOT_ADMIN

    def test_todo_creates_a_task(self, db_session, command_service, admin_user):
        _resolve_as(command_service, _make_user(admin_user.id, is_admin=True))
        options = [
            _opt("titre", "Archiver les salons"),
            _opt("date_limite", "15/01/2099"),
        ]

        answer = command_service._execute(_payload("todo", "000000000000000000", options=options))

        assert answer == MSG_TODO_CREATED
        todo = db_session.query(Todo).order_by(Todo.id.desc()).first()
        assert todo.created_by_id == admin_user.id
        assert todo.title == "Archiver les salons"
        assert todo.due_on == date(2099, 1, 15)
        assert todo.assignee_id is None

    @pytest.mark.parametrize(
        ("is_admin", "title", "day", "expected"),
        [
            (False, "Archiver", "15/01/2099", MSG_NOT_ADMIN),
            (True, "Archiver", "2099-01-15", MSG_BAD_DAY_FORMAT),
            (True, "x" * 121, "15/01/2099", MSG_TODO_INVALID),
        ],
    )
    def test_todo_refusals(
        self, db_session, command_service, admin_user, is_admin, title, day, expected
    ):
        _resolve_as(command_service, _make_user(admin_user.id, is_admin=is_admin))
        options = [_opt("titre", title), _opt("date_limite", day)]
        before = db_session.query(Todo).count()

        answer = command_service._execute(_payload("todo", "000000000000000000", options=options))

        assert answer == expected
        assert db_session.query(Todo).count() == before

    def test_infractions_long_history_is_truncated(
        self, db_session, command_service, admin_user, regular_user
    ):
        for i in range(30):
            db_session.add(
                Infraction(
                    user_id=regular_user.id,
                    reason=f"Motif {i} " + "x" * 100,
                    admin_id=admin_user.id,
                )
            )
        db_session.flush()
        _resolve_as(command_service, _make_user(admin_user.id, is_admin=True))
        payload = _payload(
            "infractions", "000000000000000000", options=[_opt("membre", regular_user.id)]
        )

        content = command_service._execute(payload)

        assert len(content) <= DISCORD_MESSAGE_MAX_LENGTH
        assert "de plus" in content
        assert "(30)" in content


class TestResolutionAndFollowup:
    def test_resolve_user_get_or_creates_and_refreshes_roles(self, command_service):
        stub = _make_user("42")
        command_service.users.get_or_create.return_value = (stub, True)

        user = command_service._resolve_user(_payload("info", "1"))

        assert user is stub
        command_service.users.get_or_create.assert_called_once_with(
            user_id="42", name="Tester", username="tester"
        )
        stub.refresh_roles.assert_called_once()

    def test_resolve_game_maps_channel_to_game(self, db_session, command_service, channel_game):
        game = command_service._resolve_game(_payload("info", channel_game.channel))
        assert game is not None
        assert game.id == channel_game.id

    def test_unknown_command_returns_notice(self, db_session, command_service, channel_game):
        assert (
            command_service._execute(_payload("inconnue", channel_game.channel))
            == MSG_UNKNOWN_COMMAND
        )

    def test_run_in_context_sends_followup(self, test_app, command_service, mock_discord):
        payload = _payload("inconnue", "000000000000000000")

        command_service._run_in_context(test_app, payload)

        mock_discord.send_interaction_followup.assert_called_once_with(
            test_app.config["DISCORD_APP_ID"], "interaction-token", MSG_UNKNOWN_COMMAND
        )


def test_a_command_is_the_caller_s_activity(db_session, mock_discord_lookups):
    caller = UserFactory(db_session)
    service = DiscordCommandService()
    service._resolve_user({"member": {"user": {"id": caller.id, "username": "x"}}})
    assert caller.last_seen_at is not None


class TestPauseCommands:
    @pytest.fixture
    def campaign(self, db_session, command_service, channel_game):
        """The channel's game, a campaign, its GM calling."""
        channel_game.type = "campaign"
        db_session.flush()
        _resolve_as(command_service, _make_user(channel_game.gm_id))
        return channel_game

    @staticmethod
    def _button(channel_id):
        payload = _payload("", channel_id)
        payload["type"] = 3
        payload["data"] = {"component_type": 2, "custom_id": DISCORD_RESUME_BUTTON_ID}
        return payload

    def test_pause_until_a_day(self, command_service, campaign):
        payload = _payload("pause", campaign.channel, options=[_opt("jusquau", "10/01/2099")])

        assert command_service._execute(payload) == MSG_PAUSED
        assert str(campaign.paused_until) == "2099-01-10"
        summary = command_service.handle_inline(_payload("info", campaign.channel))
        assert "Campagne en pause jusqu'au 10/01/2099" in summary

    def test_pause_without_a_day(self, command_service, campaign):
        assert command_service._execute(_payload("pause", campaign.channel)) == MSG_PAUSED
        assert campaign.paused_at is not None
        assert campaign.paused_until is None

    @pytest.mark.parametrize(
        ("day", "reply"),
        [("2099-01-10", MSG_BAD_DAY_FORMAT), ("10/01/2020", MSG_PAUSE_DATE_PAST)],
    )
    def test_pause_refuses_the_day(self, command_service, campaign, day, reply):
        payload = _payload("pause", campaign.channel, options=[_opt("jusquau", day)])

        assert command_service._execute(payload) == reply
        assert campaign.paused_at is None

    def test_pause_refuses_a_oneshot(self, db_session, command_service, campaign):
        campaign.type = "oneshot"
        db_session.flush()

        assert command_service._execute(_payload("pause", campaign.channel)) == MSG_NOT_A_CAMPAIGN

    def test_reprendre(self, command_service, campaign):
        command_service._execute(_payload("pause", campaign.channel))

        assert command_service._execute(_payload("reprendre", campaign.channel)) == MSG_RESUMED
        assert campaign.paused_at is None
        assert command_service._execute(_payload("reprendre", campaign.channel)) == MSG_NOT_PAUSED

    def test_the_button_resumes(self, command_service, campaign):
        command_service._execute(_payload("pause", campaign.channel))

        assert command_service._execute(self._button(campaign.channel)) == MSG_RESUMED
        assert campaign.paused_at is None

    def test_a_player_may_neither_pause_nor_resume(self, command_service, campaign):
        command_service._execute(_payload("pause", campaign.channel))
        _resolve_as(command_service, _make_user("999999999999999999"))

        for payload in (
            _payload("pause", campaign.channel),
            _payload("reprendre", campaign.channel),
            self._button(campaign.channel),
        ):
            assert command_service._execute(payload) == MSG_NOT_GM
        assert campaign.paused_at is not None


class TestWelcome:
    """``/accueillir``: the member is let in, the caller writes the welcome themselves."""

    HOST_ID = "111111111111111111"

    @staticmethod
    def _host(allowed=True):
        host = _make_user(TestWelcome.HOST_ID)
        host.has_permission.side_effect = lambda key: allowed and key == "member.welcome"
        return host

    @staticmethod
    def _run(command_service, target_id, bracket, *, member=True, bot=False):
        payload = _payload(
            "accueillir",
            "000000000000000000",
            options=[_opt("membre", target_id), _opt("tranche", bracket)],
        )
        account = {"id": target_id, "username": "ada", "global_name": "Ada", "bot": bot}
        payload["data"]["resolved"] = {
            "users": {target_id: account},
            "members": {target_id: {"roles": []}} if member else {},
        }
        return command_service._execute(payload)

    def test_a_host_lets_an_adult_in(self, db_session, command_service, mock_discord):
        ada = UserFactory(db_session)
        _resolve_as(command_service, self._host())

        content = self._run(command_service, ada.id, "18+")

        assert f"<@{ada.id}>" in content
        assert "18 ans et plus" in content
        assert MSG_WELCOME_NOTHING_POSTED in content
        assert "téléphone rouge" not in content
        assert ada.age_bracket == "18+"
        mock_discord.send_message.assert_not_called()

    def test_the_host_learns_the_rules_are_still_to_accept(
        self, test_app, db_session, command_service, published_rules, monkeypatch
    ):
        ada = UserFactory(db_session)
        _resolve_as(command_service, self._host())
        monkeypatch.setitem(test_app.config, "RULES_CHANNEL_ID", "888")

        content = self._run(command_service, ada.id, "18+")
        assert f"<@{ada.id}> n'a pas encore accepté le règlement" in content
        assert "<#888>" in content
        assert content.endswith(MSG_WELCOME_NOTHING_POSTED)

        published_rules.accept(ada.id, "general")
        assert "règlement" not in self._run(command_service, ada.id, "18+")

    def test_a_minor_s_host_is_told_to_write_in_private(
        self, test_app, db_session, command_service, monkeypatch
    ):
        ada = UserFactory(db_session)
        _resolve_as(command_service, self._host())
        monkeypatch.setitem(test_app.config, "HELPLINE_CHANNEL_ID", "777")
        content = self._run(command_service, ada.id, "15-17")
        assert "<#777>" in content
        assert "message privé" in content

        monkeypatch.setitem(test_app.config, "HELPLINE_CHANNEL_ID", None)
        assert MSG_WELCOME_NO_HELPLINE in self._run(command_service, ada.id, "15-17")

    def test_refusals_record_nothing(self, db_session, command_service):
        ada = UserFactory(db_session)
        _resolve_as(command_service, self._host(allowed=False))
        assert self._run(command_service, ada.id, "18+") == MSG_NOT_A_HOST

        _resolve_as(command_service, self._host())
        assert self._run(command_service, ada.id, "18+", member=False) == MSG_WELCOME_NOT_HERE
        assert self._run(command_service, ada.id, "18+", bot=True) == MSG_WELCOME_BOT
        assert self._run(command_service, self.HOST_ID, "18+") == MSG_WELCOME_SELF
        assert ada.age_bracket is None

    def test_the_form_from_a_member_s_message_welcomes_them(self, db_session, command_service):
        ada = UserFactory(db_session)
        _resolve_as(command_service, self._host())
        payload = {
            **_payload("", "000000000000000000"),
            "type": 5,
            "data": {
                "custom_id": "accueillir",
                "components": [
                    {"type": 18, "component": {"custom_id": "membre", "values": [ada.id]}},
                    {"type": 18, "component": {"custom_id": "tranche", "values": ["15-17"]}},
                ],
                "resolved": {
                    "users": {ada.id: {"id": ada.id, "username": "ada"}},
                    "members": {ada.id: {"roles": []}},
                },
            },
        }

        content = command_service._execute(payload)

        assert f"<@{ada.id}> reçoit le rôle joueur·euse" in content
        assert ada.age_bracket == "15-17"


class TestGmRole:
    """``/role-mj``: for oneself, or for a member; the rules are linked when they are set."""

    RULES = "https://club-jdr.fr/regles-mj/"

    @pytest.fixture(autouse=True)
    def world(self, test_app, monkeypatch):
        monkeypatch.setitem(test_app.config, "DISCORD_PLAYER_ROLE_ID", "42")
        monkeypatch.setitem(test_app.config, "DISCORD_GM_ROLE_ID", "43")
        monkeypatch.setitem(test_app.config, "GM_RULES_URL", self.RULES)

    @staticmethod
    def _caller(command_service, db_session, *, allowed=False):
        caller = UserFactory(db_session)
        caller.is_admin, caller.permissions = False, {"gm_role.grant"} if allowed else set()
        caller.refresh_roles = Mock()  # keeps these permissions
        _resolve_as(command_service, caller)
        return caller

    @staticmethod
    def _run(command_service, *, roles=("42",), target=None, here=True, bot=False):
        options = [_opt("membre", target)] if target else []
        payload = _payload("role-mj", "000000000000000000", options=options)
        payload["member"]["roles"] = list(roles)
        if target:
            payload["data"]["resolved"] = {
                "users": {target: {"id": target, "username": "ada", "bot": bot}},
                "members": {target: {"roles": list(roles)}} if here else {},
            }
        return command_service._execute(payload)

    def test_for_oneself_as_the_setting_says(self, db_session, command_service):
        self._caller(command_service, db_session)
        refused = MSG_GM_ROLE_REFUSED["GM_ROLE_GIVEN_ONLY"]
        assert self._run(command_service) == refused

        SettingsService().update(operational={"gm_role_mode": "request"})
        asked = self._run(command_service)
        assert MSG_GM_ROLE_ASKED in asked and self.RULES in asked
        assert self._run(command_service) == MSG_GM_ROLE_REFUSED["GM_ROLE_PENDING"]

        SettingsService().update(operational={"gm_role_mode": "self_service"})
        assert MSG_GM_ROLE_GIVEN in self._run(command_service)
        assert self._run(command_service, roles=()) == MSG_GM_ROLE_REFUSED["NOT_A_PLAYER"]

    def test_for_a_member(self, test_app, db_session, command_service, monkeypatch):
        ada = UserFactory(db_session)
        self._caller(command_service, db_session, allowed=True)
        given = self._run(command_service, target=ada.id)
        assert f"<@{ada.id}> reçoit le rôle MJ" in given and self.RULES in given

        monkeypatch.setitem(test_app.config, "GM_RULES_URL", None)
        assert "règles" not in self._run(command_service, target=ada.id)

    def test_refusals_for_a_member(self, db_session, command_service):
        ada = UserFactory(db_session)
        self._caller(command_service, db_session)
        refused = MSG_GM_ROLE_REFUSED_FOR["GM_ROLE_NOT_GRANTER"]
        assert self._run(command_service, target=ada.id) == refused
        # Only the caller's account is looked up: nobody creates someone else's.
        command_service.users.get_or_create.assert_called_once()

        self._caller(command_service, db_session, allowed=True)
        assert self._run(command_service, target=ada.id, here=False) == MSG_GM_ROLE_NOT_HERE
        assert self._run(command_service, target=ada.id, bot=True) == MSG_GM_ROLE_BOT
        for roles, code in (((), "NOT_A_PLAYER"), (("42", "43"), "ALREADY_GM")):
            content = self._run(command_service, target=ada.id, roles=roles)
            assert content == MSG_GM_ROLE_REFUSED_FOR[code]

    def test_naming_oneself_is_asking(self, db_session, command_service):
        caller = self._caller(command_service, db_session)
        refused = MSG_GM_ROLE_REFUSED["GM_ROLE_GIVEN_ONLY"]
        assert self._run(command_service, target=caller.id) == refused
