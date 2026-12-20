"""Tests for DecisionService: the admins' votes, their end, and what follows on Discord."""

from datetime import timedelta
from unittest.mock import Mock, patch

import pytest

from core.exceptions import DiscordAPIError, NotFoundError, UnauthorizedError, ValidationError
from core.models import Decision, DecisionVote, DiscordTask
from core.services.decision import DecisionDraft, DecisionService, decision_outcome
from core.services.discord_outbox import DiscordOutboxService
from core.services.setting import SettingsService
from core.utils.timezone import now_utc
from tests.factories import UserFactory

CHANNEL, ADMIN_ROLE = "910000000000000001", "910000000000000002"


@pytest.fixture
def discord():
    mock = Mock()
    sent = iter(range(1, 100))
    mock.create_message.side_effect = lambda *args, **kwargs: {"id": f"msg-{next(sent)}"}
    return mock


@pytest.fixture
def service(test_app, db_session, discord, monkeypatch):
    monkeypatch.setitem(test_app.config, "DECISIONS_CHANNEL_ID", CHANNEL)
    monkeypatch.setitem(test_app.config, "DISCORD_ADMIN_ROLE_ID", ADMIN_ROLE)
    db_session.query(DiscordTask).delete()
    db_session.query(Decision).delete()
    return DecisionService(
        outbox=DiscordOutboxService(discord_service=discord), discord_service=discord
    )


@pytest.fixture
def ada(db_session):
    return UserFactory(db_session, name="Ada").id


@pytest.fixture
def bob(db_session):
    return UserFactory(db_session, name="Bob").id


def _draft(**changes):
    fields = {
        "subject": " Convention ",
        "detail": "Le club y va.",
        "ends_at": now_utc() + timedelta(days=3),
        **changes,
    }
    return DecisionDraft(**fields)


@pytest.fixture
def decision(service, ada):
    return service.create(_draft(), ada)


def _votes(pour, contre, nspp=0):
    choices = ["for"] * pour + ["against"] * contre + ["abstain"] * nspp
    return [DecisionVote(choice=choice) for choice in choices]


def _embed(call):
    return call.kwargs["embeds"][0]


@pytest.mark.parametrize(
    ("votes", "outcome"),
    [
        ((0, 0), "no_quorum"),
        ((2, 0, 5), "no_quorum"),  # an abstention is no vote for or against
        ((3, 0), "adopted"),
        ((2, 1), "adopted"),  # exactly two thirds
        ((4, 2, 9), "adopted"),
        ((3, 2), "rejected"),
        ((0, 3), "rejected"),
    ],
)
def test_two_thirds_of_three_votes_at_least(votes, outcome):
    assert decision_outcome(_votes(*votes), "two_thirds") == outcome


@pytest.mark.parametrize(
    ("majority", "adopting", "rejecting"),
    [
        ("simple", (3, 2), (2, 2)),  # a tie adopts nothing
        ("three_quarters", (3, 1), (5, 2)),
        ("unanimity", (3, 0, 4), (9, 1)),
    ],
)
def test_the_other_majorities(majority, adopting, rejecting):
    assert decision_outcome(_votes(*adopting), majority) == "adopted"
    assert decision_outcome(_votes(*rejecting), majority) == "rejected"


class TestCreate:
    def test_is_posted_once_mentioning_the_admins(self, service, discord, ada):
        link = "https://discord.com/channels/1/2/3"
        decision = service.create(_draft(link=f" {link} "), ada)
        discord.create_message.assert_not_called()  # the outbox posts it

        service.outbox.drain()

        call = discord.create_message.call_args
        assert call.args == (CHANNEL,)
        assert f"<@&{ADMIN_ROLE}>" in call.kwargs["content"]
        assert call.kwargs["allowed_mentions"] == {"parse": [], "roles": [ADMIN_ROLE]}
        assert _embed(call)["title"] == "Convention"
        assert link in _embed(call)["description"]
        labels = [b["label"] for row in call.kwargs["components"] for b in row["components"]]
        assert labels == ["Pour", "Contre", "NSPP", "Clore maintenant", "Annuler le vote"]
        assert (decision.channel_id, decision.message_id) == (CHANNEL, "msg-1")

    @pytest.mark.parametrize(
        ("changes", "field"),
        [
            ({"subject": " "}, "subject"),
            ({"subject": "x" * 121}, "subject"),
            ({"detail": None}, "detail"),
            ({"detail": "x" * 1001}, "detail"),
            ({"link": "javascript:alert(1)"}, "link"),
            ({"link": "https://a.fr/) [x](https://b.fr"}, "link"),
            ({"ends_at": now_utc() + timedelta(hours=23)}, "ends_at"),
            ({"ends_at": now_utc() + timedelta(days=31)}, "ends_at"),
        ],
    )
    def test_refuses_what_is_missing_or_too_short(self, service, db_session, ada, changes, field):
        with pytest.raises(ValidationError) as error:
            service.create(_draft(**changes), ada)
        assert error.value.field == field
        assert db_session.query(Decision).count() == 0

    def test_keeps_the_rules_it_was_asked_with(self, service, discord, ada):
        before = service.create(_draft(), ada)
        rules = {"decision_majority": "simple", "decision_closes_early": False}
        SettingsService().update(operational=rules)
        after = service.create(_draft(), ada)

        assert (before.majority, before.closes_early) == ("two_thirds", True)
        assert (after.majority, after.closes_early) == ("simple", False)
        service.outbox.drain()
        first, second = (_embed(c)["description"] for c in discord.create_message.call_args_list)
        assert "au moins 2/3" in first and "dès que tous les admins ont voté" in first
        assert "plus de la moitié" in second and "dès que tous" not in second

    def test_needs_a_channel(self, service, test_app, monkeypatch, ada):
        monkeypatch.setitem(test_app.config, "DECISIONS_CHANNEL_ID", "")
        with pytest.raises(ValidationError) as error:
            service.create(_draft(), ada)
        assert error.value.code == "DECISIONS_NO_CHANNEL"


class TestVote:
    def test_one_vote_each_changeable_shown_by_name(self, service, discord, decision, ada, bob):
        service.vote(decision.id, ada, "for")
        service.vote(decision.id, bob, "for")
        service.vote(decision.id, bob, "against")

        assert [(v.user_id, v.choice) for v in decision.votes] == [(ada, "for"), (bob, "against")]
        service.outbox.drain()
        described = _embed(discord.update_message.call_args)["description"]
        assert f"**Pour (1)** : <@{ada}>" in described
        assert f"**Contre (1)** : <@{bob}>" in described
        assert "**NSPP (0)**" in described

    def test_nothing_counts_after_the_end_even_before_the_job(self, service, decision, ada):
        decision.ends_at = now_utc() - timedelta(seconds=1)
        with pytest.raises(ValidationError) as error:
            service.vote(decision.id, ada, "for")
        assert (error.value.code, decision.votes) == ("DECISION_CLOSED", [])

    def test_unknown_choice_or_decision(self, service, decision, ada):
        with pytest.raises(ValidationError):
            service.vote(decision.id, ada, "maybe")
        with pytest.raises(NotFoundError):
            service.vote(0, ada, "for")

    def test_a_deleted_account_leaves_its_vote(self, service, db_session, discord, decision, bob):
        service.vote(decision.id, bob, "for")
        decision.votes[0].user_id = None  # what the foreign key does
        db_session.flush()
        service.outbox.drain()
        described = _embed(discord.create_message.call_args)["description"]
        assert "**Pour (1)** : Ancien membre" in described


class TestEnd:
    def test_closed_at_its_end_and_answered_once(self, service, discord, decision, db_session):
        for _ in range(3):
            service.vote(decision.id, UserFactory(db_session).id, "for")
        service.outbox.drain()
        assert service.close_due() == 0

        decision.ends_at = now_utc() - timedelta(seconds=1)
        assert (service.close_due(), service.close_due()) == (1, 0)
        service.outbox.drain()

        assert (decision.outcome, decision.closed_at is not None) == ("adopted", True)
        assert discord.update_message.call_args.kwargs["components"] == []
        answer = discord.create_message.call_args
        assert answer.kwargs["reply_to"] == "msg-1"
        assert answer.kwargs["allowed_mentions"] == {"parse": []}
        assert _embed(answer)["title"] == "Décision actée : Convention"
        assert discord.create_message.call_count == 2

    def test_too_few_votes_says_how_many_are_needed(self, service, discord, decision, ada):
        service.outbox.drain()
        service.close(decision.id, ada)
        service.outbox.drain()
        result = _embed(discord.create_message.call_args)
        assert result["title"] == "Décision sans suite : Convention"
        assert "au moins 3 votes" in result["description"]

    def test_its_author_alone_closes_or_cancels(self, service, decision, bob):
        for action in (service.check_author, service.close, service.cancel):
            with pytest.raises(UnauthorizedError) as error:
                action(decision.id, bob)
            assert error.value.code == "DECISION_NOT_AUTHOR"
        assert decision.outcome is None

    def test_cancelled_counts_nothing_and_posts_no_result(self, service, discord, decision, ada):
        service.outbox.drain()
        service.cancel(decision.id, ada)
        service.outbox.drain()

        assert decision.outcome == "cancelled"
        assert "Vote annulé" in _embed(discord.update_message.call_args)["description"]
        assert discord.create_message.call_count == 1  # the question alone
        with pytest.raises(ValidationError) as error:
            service.close(decision.id, ada)
        assert error.value.code == "DECISION_CLOSED"

    def test_cancelled_before_it_was_posted_is_never_posted(self, service, discord, decision, ada):
        service.cancel(decision.id, ada)
        service.outbox.drain()
        discord.create_message.assert_not_called()


class TestEveryoneVoted:
    """``close_complete``: ``roles`` are today's, by member."""

    @pytest.fixture
    def roles(self):
        held = {}

        def look_up(user_id):
            if held[user_id] is None:
                raise held["error"]
            return held[user_id]

        with patch("core.services.decision.get_user_roles", side_effect=look_up):
            yield held

    @pytest.fixture
    def admins(self, db_session, roles, discord):
        ids = [UserFactory(db_session).id for _ in range(3)]
        roles.update({user_id: [ADMIN_ROLE] for user_id in ids})
        discord.get_role_member_counts.return_value = {ADMIN_ROLE: 3}
        return ids

    def test_closes_at_the_last_vote_abstentions_included(self, service, decision, admins):
        for user_id in admins[:2]:
            service.vote(decision.id, user_id, "for")
        assert service.close_complete() == 0

        service.vote(decision.id, admins[2], "abstain")
        assert (service.close_complete(), service.close_complete()) == (1, 0)
        assert decision.outcome == "no_quorum"

    @pytest.mark.parametrize("gone", [False, True])
    def test_a_former_admin_s_vote_replaces_nobody_s(
        self, service, discord, decision, admins, roles, gone
    ):
        for user_id in admins:
            service.vote(decision.id, user_id, "for")
        # One left the team, another joined it and has not voted.
        roles[admins[0]] = None if gone else []
        roles["error"] = DiscordAPIError("Unknown Member", 404, response={"code": 10007})
        assert service.close_complete() == 0

        discord.get_role_member_counts.return_value = {ADMIN_ROLE: 2}
        assert service.close_complete() == 1
        assert decision.outcome == "adopted"

    def test_waits_when_turned_off_or_when_discord_fails(self, service, discord, decision, admins):
        assert service.close_complete() == 0  # no vote yet: Discord is not asked
        for user_id in admins:
            service.vote(decision.id, user_id, "for")
        decision.closes_early = False
        assert service.close_complete() == 0
        discord.get_role_member_counts.assert_not_called()

        decision.closes_early = True
        discord.get_role_member_counts.side_effect = DiscordAPIError("Down", 503)
        assert service.close_complete() == 0
        assert decision.outcome is None


class TestDeletedMessage:
    def test_an_open_vote_is_posted_again(self, service, discord, decision, ada):
        service.outbox.drain()
        discord.update_message.side_effect = DiscordAPIError("Unknown Message", 404)
        service.vote(decision.id, ada, "for")
        service.outbox.drain()
        assert decision.message_id == "msg-2"

    def test_the_result_is_posted_alone(self, service, discord, db_session, decision, ada):
        service.outbox.drain()
        discord.update_message.side_effect = DiscordAPIError("Unknown Message", 404)
        discord.create_message.side_effect = [
            DiscordAPIError("Unknown message reference", 400),
            {"id": "msg-9"},
        ]
        service.close(decision.id, ada)
        service.outbox.drain()

        assert "reply_to" not in discord.create_message.call_args.kwargs
        assert {task.status for task in db_session.query(DiscordTask)} == {"done"}
