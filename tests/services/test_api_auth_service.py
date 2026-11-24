"""Tests for ApiAuthService: Discord login and rotating refresh tokens."""

from datetime import timedelta
from unittest.mock import patch

import pytest

from config.constants import API_REFRESH_REUSE_GRACE, API_REFRESH_TOKEN_RETENTION
from core.client.discord_oauth import DiscordOAuthConfig
from core.exceptions import DiscordAPIError, UnauthorizedError
from core.models import ApiRefreshToken, User
from core.services.api_auth import ApiAuthService, hash_token
from core.utils.timezone import now_utc
from tests.constants import TEST_ADMIN_USER_ID, TEST_REGULAR_USER_ID

OAUTH = DiscordOAuthConfig("client", "secret", "https://qm.test/api/v1/auth/discord/callback/")
DISCORD_USER = {"id": TEST_REGULAR_USER_ID, "username": "testuser", "global_name": "Test"}


@pytest.fixture
def roles(test_app):
    """Patch Discord role/profile lookups; ``roles.player`` toggles the player role."""

    class Roles:
        player = True
        error = None  # what Discord answers instead

    state = Roles()
    player_role = test_app.config["DISCORD_PLAYER_ROLE_ID"]

    def lookup(_uid):
        if state.error:
            raise state.error
        return [player_role] if state.player else []

    with (
        patch(
            "core.models.user.get_user_roles",
            side_effect=lookup,
        ),
        patch(
            "core.models.user.get_user_profile",
            return_value={"name": "Test", "avatar": "/a.webp", "username": "testuser"},
        ),
    ):
        yield state


@pytest.fixture
def service():
    return ApiAuthService()


def _row(db_session, raw):
    return db_session.query(ApiRefreshToken).filter_by(token_hash=hash_token(raw)).one()


class TestLastSeen:
    def test_recorded_to_the_hour_by_login_and_renewal(self, db_session, roles, service):
        user, issued = service.open_session(DISCORD_USER)
        assert now_utc() - user.last_seen_at < timedelta(minutes=1)

        recent = now_utc() - timedelta(minutes=30)
        user.last_seen_at = recent
        _, issued = service.rotate(issued.token)
        assert user.last_seen_at == recent

        user.last_seen_at = now_utc() - timedelta(hours=2)
        service.rotate(issued.token)
        assert now_utc() - user.last_seen_at < timedelta(minutes=1)

    def test_recorded_by_the_token_exchange(self, db_session, roles, service):
        with patch(
            "core.services.api_auth.discord_oauth.fetch_current_user", return_value=DISCORD_USER
        ):
            user = service.user_from_discord_token("token")
        assert user.last_seen_at is not None

    def test_an_admin_viewing_as_a_member_is_not_their_activity(self, db_session, service):
        target = db_session.get(User, TEST_REGULAR_USER_ID)
        target.last_seen_at = None
        raw = service._issue(target.id, "family", TEST_ADMIN_USER_ID).token
        with patch.object(service, "_check_impersonator"):
            service.rotate(raw)
        assert target.last_seen_at is None


class TestOpenSession:
    def test_issues_a_hashed_token(self, db_session, roles, service):
        user, issued = service.open_session(DISCORD_USER)

        assert user.id == TEST_REGULAR_USER_ID
        row = _row(db_session, issued.token)
        assert row.token_hash != issued.token
        assert row.user_id == TEST_REGULAR_USER_ID
        assert row.used_at is None and row.revoked_at is None
        assert row.expires_at == issued.expires_at

    def test_each_login_is_its_own_family(self, db_session, roles, service):
        _, first = service.open_session(DISCORD_USER)
        _, second = service.open_session(DISCORD_USER)
        assert _row(db_session, first.token).family_id != _row(db_session, second.token).family_id

    def test_refuses_a_non_player(self, db_session, roles, service):
        roles.player = False
        with pytest.raises(UnauthorizedError) as exc:
            service.open_session(DISCORD_USER)
        assert exc.value.code == "NOT_A_PLAYER"

    def test_discord_outage_is_not_a_missing_role(self, db_session, roles, service):
        roles.error = DiscordAPIError("down", status_code=503)
        with pytest.raises(DiscordAPIError):
            service.open_session(DISCORD_USER)

    def test_login_with_code_exchanges_then_fetches_the_user(self, db_session, roles, service):
        with (
            patch("core.client.discord_oauth.exchange_code", return_value="dtok") as exchange,
            patch(
                "core.client.discord_oauth.fetch_current_user", return_value=DISCORD_USER
            ) as fetch,
        ):
            user, issued = service.login_with_discord_code(OAUTH, "the-code")

        exchange.assert_called_once_with(OAUTH, "the-code")
        fetch.assert_called_once_with("dtok")
        assert user.id == TEST_REGULAR_USER_ID
        assert issued.token

    def test_user_from_discord_token_opens_no_session(self, db_session, roles, service):
        before = db_session.query(ApiRefreshToken).count()
        with patch("core.client.discord_oauth.fetch_current_user", return_value=DISCORD_USER):
            user = service.user_from_discord_token("dtok")
        assert user.id == TEST_REGULAR_USER_ID
        assert db_session.query(ApiRefreshToken).count() == before

    def test_user_from_discord_token_refuses_a_non_player(self, db_session, roles, service):
        roles.player = False
        with patch("core.client.discord_oauth.fetch_current_user", return_value=DISCORD_USER):
            with pytest.raises(UnauthorizedError) as exc:
                service.user_from_discord_token("dtok")
        assert exc.value.code == "NOT_A_PLAYER"


class TestRotate:
    def test_rotates_within_the_family(self, db_session, roles, service):
        _, issued = service.open_session(DISCORD_USER)

        user, rotated = service.rotate(issued.token)

        assert user.id == TEST_REGULAR_USER_ID
        assert rotated.token != issued.token
        old, new = _row(db_session, issued.token), _row(db_session, rotated.token)
        assert old.used_at is not None
        assert new.family_id == old.family_id
        assert new.used_at is None

    @pytest.mark.parametrize("raw", ["", "not-a-token"])
    def test_unknown_token_is_refused(self, db_session, roles, service, raw):
        with pytest.raises(UnauthorizedError) as exc:
            service.rotate(raw)
        assert exc.value.code == "INVALID_REFRESH_TOKEN"

    def test_expired_token_is_refused(self, db_session, roles, service):
        _, issued = service.open_session(DISCORD_USER)
        _row(db_session, issued.token).expires_at = now_utc() - timedelta(seconds=1)
        db_session.commit()

        with pytest.raises(UnauthorizedError) as exc:
            service.rotate(issued.token)
        assert exc.value.code == "INVALID_REFRESH_TOKEN"

    def test_repeat_within_grace_gets_another_successor(self, db_session, roles, service):
        _, issued = service.open_session(DISCORD_USER)
        _, lost = service.rotate(issued.token)
        first_use = _row(db_session, issued.token).used_at

        _, received = service.rotate(issued.token)

        assert received.token != lost.token
        assert received.family_id == issued.family_id
        assert _row(db_session, issued.token).used_at == first_use  # the window is not extended
        service.rotate(lost.token)
        service.rotate(received.token)

    def test_repeat_within_grace_is_refused_once_logged_out(self, db_session, roles, service):
        _, issued = service.open_session(DISCORD_USER)
        _, rotated = service.rotate(issued.token)
        service.revoke(rotated.token)

        with pytest.raises(UnauthorizedError) as exc:
            service.rotate(issued.token)
        assert exc.value.code == "INVALID_REFRESH_TOKEN"

    def test_reuse_after_grace_revokes_the_family(self, db_session, roles, service):
        _, issued = service.open_session(DISCORD_USER)
        _, rotated = service.rotate(issued.token)
        _row(db_session, issued.token).used_at = (
            now_utc() - API_REFRESH_REUSE_GRACE - timedelta(seconds=1)
        )
        db_session.commit()

        with pytest.raises(UnauthorizedError) as exc:
            service.rotate(issued.token)
        assert exc.value.code == "REFRESH_TOKEN_REUSED"

        assert _row(db_session, rotated.token).revoked_at is not None
        with pytest.raises(UnauthorizedError) as exc:
            service.rotate(rotated.token)
        assert exc.value.code == "INVALID_REFRESH_TOKEN"

    def test_reuse_leaves_other_sessions_alone(self, db_session, roles, service):
        _, phone = service.open_session(DISCORD_USER)
        _, laptop = service.open_session(DISCORD_USER)
        service.rotate(phone.token)
        _row(db_session, phone.token).used_at = now_utc() - timedelta(hours=1)
        db_session.commit()

        with pytest.raises(UnauthorizedError):
            service.rotate(phone.token)

        service.rotate(laptop.token)

    def test_lost_player_role_revokes_the_family(self, db_session, roles, service):
        _, issued = service.open_session(DISCORD_USER)
        roles.player = False

        with pytest.raises(UnauthorizedError) as exc:
            service.rotate(issued.token)

        assert exc.value.code == "NOT_A_PLAYER"
        assert _row(db_session, issued.token).revoked_at is not None

    def test_leaving_the_server_revokes_the_family(self, db_session, roles, service):
        _, issued = service.open_session(DISCORD_USER)
        roles.error = DiscordAPIError("Unknown Member", status_code=404)

        with pytest.raises(UnauthorizedError) as exc:
            service.rotate(issued.token)

        assert exc.value.code == "NOT_A_PLAYER"
        assert _row(db_session, issued.token).revoked_at is not None

    @pytest.mark.parametrize(
        "error", [DiscordAPIError("down", 503), DiscordAPIError("slow down", 429), OSError("x")]
    )
    def test_discord_outage_keeps_the_session(self, db_session, roles, service, error):
        _, issued = service.open_session(DISCORD_USER)
        roles.error = error

        user, during = service.rotate(issued.token)
        assert user.roles_known is False
        assert not (user.is_player or user.is_gm or user.is_admin or user.permissions)

        roles.error = None
        user, _ = service.rotate(during.token)
        assert user.roles_known and user.is_player


class TestRevoke:
    def test_logout_revokes_the_whole_family(self, db_session, roles, service):
        _, issued = service.open_session(DISCORD_USER)
        _, rotated = service.rotate(issued.token)

        service.revoke(rotated.token)

        assert _row(db_session, rotated.token).revoked_at is not None
        assert _row(db_session, issued.token).revoked_at is not None

    @pytest.mark.parametrize("raw", [None, "", "unknown"])
    def test_logout_ignores_unknown_tokens(self, db_session, service, raw):
        service.revoke(raw)

    def test_logout_twice_is_harmless(self, db_session, roles, service):
        _, issued = service.open_session(DISCORD_USER)
        service.revoke(issued.token)
        service.revoke(issued.token)

    def test_revoke_all_for_user(self, db_session, roles, service):
        _, a = service.open_session(DISCORD_USER)
        _, b = service.open_session(DISCORD_USER)

        assert service.revoke_all_for_user(TEST_REGULAR_USER_ID) >= 2

        for raw in (a.token, b.token):
            assert _row(db_session, raw).revoked_at is not None


class TestPrune:
    def test_deletes_only_stale_rows(self, db_session, roles, service):
        _, current = service.open_session(DISCORD_USER)
        _, used = service.open_session(DISCORD_USER)
        _, old_revoked = service.open_session(DISCORD_USER)
        _, old_expired = service.open_session(DISCORD_USER)
        service.rotate(used.token)
        stale = now_utc() - API_REFRESH_TOKEN_RETENTION - timedelta(days=1)
        _row(db_session, old_revoked.token).revoked_at = stale
        _row(db_session, old_expired.token).expires_at = stale
        db_session.commit()

        assert service.prune() >= 2

        remaining = {row.token_hash for row in db_session.query(ApiRefreshToken.token_hash).all()}
        assert hash_token(current.token) in remaining
        assert hash_token(used.token) in remaining  # kept for reuse detection
        assert hash_token(old_revoked.token) not in remaining
        assert hash_token(old_expired.token) not in remaining
