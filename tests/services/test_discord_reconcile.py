"""Tests for the daily game access reconcile (DiscordReconcileService)."""

import pytest

from core.exceptions import DiscordAPIError
from core.repositories.discord_task import DiscordTaskRepository
from core.services.discord_outbox import DiscordOutboxService
from core.services.discord_reconcile import DiscordReconcileService


@pytest.fixture
def reconcile(mock_discord):
    """Reconcile service reading the mocked Discord.

    The shared dev DB may hold other live games: give every Discord read a
    well-formed default answer so they are compared too, harmlessly.
    """
    mock_discord.get_user.return_value = {"roles": []}
    mock_discord.get_channel.return_value = {"permission_overwrites": []}
    mock_discord.list_roles.return_value = [{"id": "role_123"}]
    return DiscordReconcileService(discord_service=mock_discord)


@pytest.fixture
def role_game(db_session, sample_game, regular_user):
    """An open game in role mode with one player."""
    sample_game.status = "open"
    sample_game.role = "role_123"
    sample_game.channel = "channel_123"
    sample_game.players.append(regular_user)
    db_session.commit()
    return sample_game


@pytest.fixture
def direct_game(db_session, sample_game, regular_user):
    """An open game in direct-permission mode (no role) with one player."""
    sample_game.status = "open"
    sample_game.role = None
    sample_game.channel = "channel_123"
    sample_game.players.append(regular_user)
    db_session.commit()
    return sample_game


def _grants(game):
    return [
        t
        for t in DiscordTaskRepository().list_for_game(game.id)
        if t.task_type == "grant_game_access"
    ]


class TestRoleMode:
    def test_player_missing_role_gets_a_grant_enqueued(
        self, db_session, reconcile, mock_discord, role_game, regular_user
    ):
        mock_discord.get_user.return_value = {"roles": ["other_role"]}

        report = reconcile.reconcile_game_access()

        assert report.granted >= 1
        grants = _grants(role_game)
        assert [t.payload["user_id"] for t in grants] == [regular_user.id]
        assert grants[0].status == "pending"

    def test_player_with_role_needs_nothing(self, db_session, reconcile, mock_discord, role_game):
        mock_discord.get_user.return_value = {"roles": ["role_123"]}

        reconcile.reconcile_game_access()

        assert _grants(role_game) == []

    def test_player_who_left_the_server_is_ignored(
        self, db_session, reconcile, mock_discord, role_game
    ):
        mock_discord.get_user.side_effect = DiscordAPIError(
            "Unknown Member", 404, response={"code": 10007}
        )

        reconcile.reconcile_game_access()

        assert _grants(role_game) == []

    @pytest.mark.parametrize(
        "error",
        [
            DiscordAPIError("Bad gateway", 502),
            DiscordAPIError("Unknown Guild", 404, response={"code": 10004}),
        ],
    )
    def test_discord_failure_is_counted_and_skipped(
        self, db_session, reconcile, mock_discord, role_game, error
    ):
        mock_discord.get_user.side_effect = error

        report = reconcile.reconcile_game_access()

        assert report.errors >= 1
        assert _grants(role_game) == []

    def test_role_deleted_on_discord_is_reported_not_granted(
        self, db_session, reconcile, mock_discord, role_game
    ):
        mock_discord.list_roles.return_value = [{"id": "other_role"}]

        report = reconcile.reconcile_game_access()

        assert report.missing_role >= 1
        assert f"game {role_game.id}: role role_123 no longer on Discord" in report.details
        assert _grants(role_game) == []

    def test_roles_lookup_failure_checks_nothing(
        self, db_session, reconcile, mock_discord, role_game
    ):
        mock_discord.list_roles.side_effect = DiscordAPIError("Bad gateway", 502)

        report = reconcile.reconcile_game_access()

        assert (report.errors, report.checked) == (1, 0)
        assert _grants(role_game) == []
        mock_discord.get_user.assert_not_called()


class TestDirectMode:
    def test_missing_overwrite_is_granted_extra_one_only_reported(
        self, db_session, reconcile, mock_discord, direct_game, regular_user
    ):
        mock_discord.get_channel.return_value = {
            "permission_overwrites": [
                {"id": direct_game.gm_id, "type": 1},  # the GM: expected
                {"id": "999", "type": 1},  # someone else: reported, kept
                {"id": "guild", "type": 0},  # a role: ignored
            ]
        }

        report = reconcile.reconcile_game_access()

        assert [t.payload["user_id"] for t in _grants(direct_game)] == [regular_user.id]
        assert f"game {direct_game.id}: overwrite for non-player 999" in report.details
        mock_discord.delete_channel_permission.assert_not_called()

    def test_enqueued_grant_drains_to_an_overwrite(
        self, db_session, reconcile, mock_discord, direct_game, regular_user
    ):
        mock_discord.get_channel.return_value = {"permission_overwrites": []}
        reconcile.reconcile_game_access()

        # Other live games of the shared DB may queue grants too: drain them all.
        DiscordOutboxService(discord_service=mock_discord).drain(batch_size=10_000)

        granted = [c.args[:2] for c in mock_discord.set_channel_permission.call_args_list]
        assert ("channel_123", regular_user.id) in granted


def test_game_with_unfinished_task_is_skipped(db_session, reconcile, mock_discord, role_game):
    DiscordOutboxService().enqueue_game_embed(role_game, "annonce")
    db_session.commit()
    mock_discord.get_user.return_value = {"roles": []}

    report = reconcile.reconcile_game_access()

    assert report.skipped >= 1
    assert _grants(role_game) == []


def test_archived_and_channelless_games_are_not_checked(
    db_session, reconcile, mock_discord, sample_game, regular_user
):
    sample_game.status = "archived"
    sample_game.role = "role_123"
    sample_game.channel = "channel_123"
    sample_game.players.append(regular_user)
    db_session.commit()
    mock_discord.get_user.return_value = {"roles": []}

    reconcile.reconcile_game_access()

    assert _grants(sample_game) == []
