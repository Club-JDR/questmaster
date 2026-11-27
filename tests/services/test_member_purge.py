"""The inactivity purge: who is due, what goes, what stays."""

from datetime import timedelta
from unittest.mock import patch

import pytest

from config.constants import FORMER_MEMBER_ID, INACTIVE_MEMBER_RETENTION
from core.exceptions import NotFoundError, ValidationError
from core.extensions import cache
from core.models import (
    ApiRefreshToken,
    DiscordTask,
    Game,
    GameEvent,
    GameViewer,
    Infraction,
    Kudos,
    PermissionGrant,
    User,
    UserSystemInterest,
    UserTrophy,
)
from core.repositories.game import GameRepository
from core.repositories.setting import SettingRepository
from core.services.api_auth import ApiAuthService
from core.services.member_purge import RECORDED_SINCE_KEY, MemberPurgeService
from core.services.user import UserService
from core.utils.timezone import now_utc
from qm.cli import delete_member_command, purge_inactive_members_command
from tests.factories import (
    GameEventFactory,
    GameFactory,
    GameSessionFactory,
    InfractionFactory,
    TrophyFactory,
    UserFactory,
    UserTrophyFactory,
)

LONG_AGO = now_utc() - INACTIVE_MEMBER_RETENTION - timedelta(days=30)
RECENT = now_utc() - timedelta(days=30)


@pytest.fixture
def service(db_session):
    SettingRepository().upsert(RECORDED_SINCE_KEY, LONG_AGO.isoformat())
    # The development database's own members are not this test's.
    db_session.query(User).update({"last_seen_at": now_utc()}, synchronize_session=False)
    return MemberPurgeService()


@pytest.fixture
def gone(db_session, service):
    """A member last seen too long ago."""
    user = UserFactory(db_session, username="jean-dupont")
    user.last_seen_at = LONG_AGO
    db_session.commit()
    return user


def _due(service):
    return [user_id for user_id, _ in service.list_inactive()]


class TestWhoIsDue:
    def test_a_member_last_seen_three_years_ago(self, service, gone):
        assert _due(service) == [gone.id]

    def test_not_one_seen_since(self, service, gone, db_session):
        gone.last_seen_at = RECENT
        db_session.commit()
        assert _due(service) == []

    @pytest.mark.parametrize("role", ["gm", "player"])
    @pytest.mark.parametrize("dated", ["game", "session"])
    def test_not_one_who_played_since(self, service, gone, db_session, role, dated):
        date = RECENT if dated == "game" else LONG_AGO
        gm = gone if role == "gm" else UserFactory(db_session, last_seen_at=None)
        game = GameFactory(db_session, status="archived", gm_id=gm.id, date=date)
        if role == "player":
            game.players.append(gone)
        if dated == "session":
            GameSessionFactory(
                db_session, game_id=game.id, start=RECENT, end=RECENT + timedelta(hours=3)
            )
        db_session.commit()
        assert gone.id not in _due(service)

    def test_not_one_with_a_recent_event_follow_or_infraction(self, service, gone, db_session):
        other = GameFactory(db_session, status="archived", date=LONG_AGO)
        rows = (
            lambda: GameEventFactory(db_session, game_id=other.id, user_id=gone.id),
            lambda: InfractionFactory(db_session, user_id=gone.id),
            lambda: db_session.add(GameViewer(game_id=other.id, user_id=gone.id)),
        )
        for add in rows:
            nested = db_session.begin_nested()
            add()
            db_session.flush()
            assert gone.id not in [u for u, _ in service.repo.find_inactive(RECENT, LONG_AGO)]
            nested.rollback()

    @pytest.mark.parametrize("status", ["open", "closed"])
    @pytest.mark.parametrize("role", ["gm", "player"])
    def test_not_one_with_a_live_game(self, service, gone, db_session, status, role):
        game = GameFactory(db_session, status=status, date=LONG_AGO)
        if role == "gm":
            game.gm_id = gone.id
        else:
            game.players.append(gone)
        db_session.commit()
        assert gone.id not in _due(service)

    def test_one_never_seen_counts_from_when_it_was_recorded(self, service, gone, db_session):
        gone.last_seen_at = None
        db_session.commit()
        assert _due(service) == [gone.id]
        SettingRepository().upsert(RECORDED_SINCE_KEY, RECENT.isoformat())
        assert _due(service) == []

    def test_one_never_seen_who_left_the_server_counts_from_then(self, service, gone, db_session):
        SettingRepository().upsert(RECORDED_SINCE_KEY, RECENT.isoformat())
        gone.last_seen_at = None
        gone.not_player_as_of = LONG_AGO.replace(tzinfo=None)
        db_session.commit()
        assert _due(service) == [gone.id]

    def test_the_first_run_starts_the_clock(self, service, gone, db_session):
        SettingRepository().delete_by_key(RECORDED_SINCE_KEY)
        gone.last_seen_at = None
        db_session.commit()
        assert service.purge() == 0
        assert SettingRepository().get_by_key(RECORDED_SINCE_KEY) is not None


class TestWhatGoes:
    def test_everything_of_the_member(self, service, gone, db_session, default_system):
        user_id = gone.id
        game = GameFactory(db_session, status="archived", date=LONG_AGO)
        game.players.append(gone)
        trophy = TrophyFactory(db_session)
        UserTrophyFactory(db_session, user_id=user_id, trophy_id=trophy.id)
        event = GameEventFactory(db_session, game_id=game.id, user_id=user_id, timestamp=LONG_AGO)
        InfractionFactory(db_session, user_id=user_id, created_at=LONG_AGO)
        db_session.add_all(
            [
                GameViewer(game_id=game.id, user_id=user_id, created_at=LONG_AGO),
                UserSystemInterest(user_id=user_id, system_id=default_system.id, role="gm"),
                PermissionGrant(
                    permission_key="users.view", subject_type="user", subject_id=user_id
                ),
                DiscordTask(
                    task_type="grant_game_access", payload={"user_id": user_id}, status="failed"
                ),
            ]
        )
        other = UserFactory(db_session, last_seen_at=now_utc())
        db_session.add_all(
            [
                Kudos(giver_id=user_id, receiver_id=other.id, game_id=game.id),
                Kudos(giver_id=other.id, receiver_id=user_id, game_id=game.id, message="Merci"),
            ]
        )
        db_session.commit()
        ApiAuthService()._issue(user_id, "family")
        cache.set(f"user_profile_{user_id}", {"name": "Jean"})
        event_id, game_id = event.id, game.id

        assert service.purge() == 1

        for model in (GameViewer, UserTrophy, UserSystemInterest, ApiRefreshToken):
            assert db_session.query(model).filter_by(user_id=user_id).count() == 0, model
        assert db_session.query(PermissionGrant).filter_by(subject_id=user_id).count() == 0
        assert db_session.query(Kudos).filter_by(giver_id=user_id).count() == 0
        assert db_session.query(Kudos).filter_by(receiver_id=user_id).count() == 0
        assert (
            db_session.query(DiscordTask)
            .filter(DiscordTask.payload["user_id"].astext == user_id)
            .count()
            == 0
        )
        assert db_session.query(User).filter_by(id=user_id).count() == 0
        assert db_session.get(GameEvent, event_id).user_id is None
        infraction = db_session.query(Infraction).filter_by(user_id=user_id).one()
        assert infraction.user is None
        assert db_session.get(Game, game_id).players == []
        assert cache.get(f"user_profile_{user_id}") is None

    def test_their_archived_games_stay_without_their_name(self, service, gone, db_session):
        games = [
            GameFactory(
                db_session,
                name="La Crypte",
                slug=f"la-crypte-{n}-par-jean-dupont",
                status="archived",
                gm_id=gone.id,
                date=LONG_AGO,
            )
            for n in range(2)
        ]
        player = UserFactory(db_session, last_seen_at=RECENT)
        games[0].players.append(player)
        db_session.commit()
        ids = [game.id for game in games]

        assert service.purge() == 1

        kept = [db_session.get(Game, game_id) for game_id in ids]
        assert [game.gm_id for game in kept] == [FORMER_MEMBER_ID] * 2
        assert kept[0].gm.name == "Ancien membre"
        assert kept[0].players == [player]
        assert len({game.slug for game in kept}) == 2
        assert not any("jean-dupont" in game.slug for game in kept)

    def test_their_drafts_go(self, service, gone, db_session):
        draft = GameFactory(db_session, status="draft", gm_id=gone.id, date=LONG_AGO)
        draft.players.append(UserFactory(db_session, last_seen_at=RECENT))
        db_session.commit()
        draft_id = draft.id
        assert service.purge() == 1
        assert db_session.get(Game, draft_id) is None

    def test_others_are_untouched(self, service, gone, db_session):
        other = UserFactory(db_session, last_seen_at=RECENT)
        db_session.commit()
        before = db_session.query(User).count()
        service.purge()
        assert db_session.query(User).filter_by(id=other.id).count() == 1
        # The member went, the former member's account came (or was there).
        assert before - db_session.query(User).count() in (0, 1)


class TestBrakes:
    def test_a_member_back_since_the_listing_is_kept(self, service, gone, db_session):
        listed = service.list_inactive()
        gone.last_seen_at = now_utc()
        db_session.commit()
        with patch.object(service, "list_inactive", return_value=listed):
            assert service.purge() == 0
        assert db_session.query(User).filter_by(id=gone.id).count() == 1

    def test_abnormally_many_stops_it(self, service, gone):
        with patch("core.services.member_purge.MEMBER_PURGE_ABNORMAL", 0):
            with pytest.raises(ValidationError) as refused:
                service.purge()
            assert refused.value.code == "TOO_MANY_INACTIVE"
            assert service.purge(force=True) == 1

    def test_a_run_deletes_a_limited_number(self, service, gone, db_session):
        UserFactory(db_session, last_seen_at=LONG_AGO)
        db_session.commit()
        assert service.purge(limit=1) == 1
        assert len(_due(service)) == 1

    def test_failures_do_not_use_up_the_limit(self, service, gone, db_session, caplog):
        stuck = UserFactory(db_session, last_seen_at=LONG_AGO - timedelta(days=1))
        db_session.commit()
        stuck_id, gone_id = stuck.id, gone.id
        original = service.repo.delete_member

        def fail(user_id):
            if user_id == stuck_id:
                raise RuntimeError("boom")
            original(user_id)

        with patch.object(service.repo, "delete_member", side_effect=fail):
            assert service.purge(limit=1) == 1
        assert db_session.query(User).filter_by(id=gone_id).count() == 0
        assert stuck_id in caplog.text

    def test_one_failure_leaves_the_member_whole_and_the_others_go(
        self, service, gone, db_session
    ):
        other = UserFactory(db_session, last_seen_at=LONG_AGO - timedelta(days=1))
        db_session.commit()
        other_id, gone_id = other.id, gone.id
        original = service.repo.delete_member

        def fail(user_id):
            if user_id == other_id:
                raise RuntimeError("boom")
            original(user_id)

        with patch.object(service.repo, "delete_member", side_effect=fail):
            assert service.purge() == 1
        left = {u for (u,) in db_session.query(User.id).filter(User.id.in_([other_id, gone_id]))}
        assert left == {other_id}

    def test_the_command_only_lists_without_apply(self, test_app, service, gone, db_session):
        runner = test_app.test_cli_runner()
        output = runner.invoke(purge_inactive_members_command).output
        assert gone.id in output and "Deleted" not in output
        assert db_session.query(User).filter_by(id=gone.id).count() == 1
        output = runner.invoke(purge_inactive_members_command, ["--apply"]).output
        assert "Deleted: 1" in output


def test_the_former_member_is_nobody_s_to_find(service, gone, db_session):
    GameFactory(db_session, status="archived", gm_id=gone.id, date=LONG_AGO, trophies_awarded=True)
    db_session.commit()
    service.purge()
    assert FORMER_MEMBER_ID not in _due(service)
    assert UserService().search("Ancien membre") == []
    game = db_session.query(Game).filter_by(gm_id=FORMER_MEMBER_ID).first()
    gms = [user.id for user in _run_history(game.system_id)]
    assert FORMER_MEMBER_ID not in gms
    assert GameRepository().get_for_update(game.id).gm.name == "Ancien membre"


def _run_history(system_id):
    from core.repositories.system import SystemRepository

    return SystemRepository().get_gm_history(system_id)


class TestOnRequest:
    def test_deletes_an_active_member(self, service, gone, db_session):
        gone.last_seen_at = now_utc()
        db_session.commit()
        user_id = gone.id
        service.delete_member(user_id, dry_run=True)
        assert db_session.query(User).filter_by(id=user_id).count() == 1
        service.delete_member(user_id)
        assert db_session.query(User).filter_by(id=user_id).count() == 0

    @pytest.mark.parametrize("role", ["gm", "player"])
    def test_not_with_a_live_game(self, service, gone, db_session, role):
        game = GameFactory(db_session, status="open")
        if role == "gm":
            game.gm_id = gone.id
        else:
            game.players.append(gone)
        db_session.commit()
        with pytest.raises(ValidationError) as refused:
            service.delete_member(gone.id)
        assert refused.value.details["games"] == [game.slug]

    @pytest.mark.parametrize("user_id", ["99999999999999999", FORMER_MEMBER_ID])
    def test_nobody(self, service, user_id):
        with pytest.raises(NotFoundError):
            service.delete_member(user_id)

    def test_the_command_checks_then_applies(self, test_app, service, gone, db_session):
        runner = test_app.test_cli_runner()
        user_id = gone.id
        assert "--apply" in runner.invoke(delete_member_command, [user_id]).output
        assert "Deleted." in runner.invoke(delete_member_command, [user_id, "--apply"]).output
        again = runner.invoke(delete_member_command, [user_id, "--apply"])
        assert again.exit_code == 1 and "not found" in again.output

    def test_infractions_come_back_with_the_member(self, service, gone, db_session):
        user_id = gone.id
        InfractionFactory(db_session, user_id=user_id)
        db_session.commit()
        service.delete_member(user_id)
        UserFactory(db_session, id=user_id, name="Revenu")
        db_session.commit()
        assert db_session.query(Infraction).filter_by(user_id=user_id).one().user.id == user_id
