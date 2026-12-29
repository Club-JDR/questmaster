"""Tests for DecisionService: the admins' votes, their end, and what follows on Discord."""

from datetime import timedelta
from unittest.mock import Mock, patch

import pytest

from core.exceptions import DiscordAPIError, NotFoundError, UnauthorizedError, ValidationError
from core.models import AppSetting, Decision, DecisionVote, DiscordTask
from core.services.decision import (
    DecisionChange,
    DecisionDraft,
    DecisionService,
    decision_outcome,
)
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
    db_session.query(AppSetting).delete()  # the settings page's values, and the votes' rules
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


@pytest.mark.parametrize(
    ("min_votes", "votes", "outcome"),
    [
        (1, (1, 0), "adopted"),
        (1, (0, 1), "rejected"),
        (1, (0, 0, 3), "no_quorum"),  # abstentions never count
        (5, (4, 0), "no_quorum"),
        (5, (5, 0), "adopted"),
    ],
)
def test_the_minimum_of_votes_is_the_votes_own(min_votes, votes, outcome):
    assert decision_outcome(_votes(*votes), "two_thirds", min_votes) == outcome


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
        rules = {
            "decision_majority": "simple",
            "decision_min_votes": 1,
            "decision_closes_early": False,
        }
        SettingsService().update(operational=rules)
        after = service.create(_draft(), ada)

        assert (before.majority, before.min_votes, before.closes_early) == ("two_thirds", 3, True)
        assert (after.majority, after.min_votes, after.closes_early) == ("simple", 1, False)
        service.outbox.drain()
        first, second = (_embed(c)["description"] for c in discord.create_message.call_args_list)
        assert "au moins 2/3" in first and "dès que tous les admins ont voté" in first
        assert "avec 3 votes au minimum" in first
        assert "plus de la moitié" in second and "dès que tous" not in second
        assert "avec 1 vote au minimum" in second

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

    def test_counts_with_the_minimum_it_was_asked_with(self, service, discord, ada, bob):
        SettingsService().update(operational={"decision_min_votes": 1})
        lone = service.create(_draft(), ada)
        SettingsService().update(operational={"decision_min_votes": 3})
        service.vote(lone.id, bob, "for")
        service.outbox.drain()
        service.close(lone.id, ada)
        service.outbox.drain()

        assert lone.outcome == "adopted"
        assert _embed(discord.create_message.call_args)["title"] == "Décision actée : Convention"

    def test_one_vote_short_of_a_minimum_of_one_says_so(self, service, discord, ada):
        SettingsService().update(operational={"decision_min_votes": 1})
        decision = service.create(_draft(), ada)
        service.outbox.drain()
        service.close(decision.id, ada)
        service.outbox.drain()
        assert (
            "au moins 1 vote Pour ou Contre"
            in _embed(discord.create_message.call_args)["description"]
        )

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


def _fix(votes, reason="Vote mal compté"):
    """A correction of a closed decision's votes."""
    return DecisionChange(votes=votes, reason=reason)


@pytest.fixture
def closed(service, db_session, decision, ada, bob):
    """Adopted by Ada and Bob, Carl abstaining, posted and answered."""
    carl = UserFactory(db_session, name="Carl").id
    service.outbox.drain()  # posted
    for user_id, choice in ((ada, "for"), (bob, "for"), (carl, "abstain")):
        service.vote(decision.id, user_id, choice)
    decision.min_votes = 1
    service.close(decision.id, ada)
    service.outbox.drain()
    assert decision.outcome == "adopted"
    return decision


class TestEditOpen:
    def test_any_admin_fixes_a_typo_no_reason_the_votes_kept(
        self, service, discord, decision, ada, bob
    ):
        service.vote(decision.id, ada, "for")
        service.outbox.drain()

        change = DecisionChange(subject=" Convention 2027 ", link="https://a.fr/x")
        service.edit(decision.id, change, bob)

        assert (decision.subject, decision.link, len(decision.votes)) == (
            "Convention 2027",
            "https://a.fr/x",
            1,
        )
        (edit,) = decision.edits
        assert (edit.user_id, edit.reason, edit.reset_votes) == (bob, None, False)
        assert edit.changes == [
            {"field": "subject", "before": "Convention", "after": "Convention 2027"},
            {"field": "link", "before": None, "after": "https://a.fr/x"},
        ]
        service.outbox.drain()
        described = _embed(discord.update_message.call_args)["description"]
        assert f"**Modifiée par** <@{bob}> <t:" in described
        assert described.rstrip().endswith(":f>")  # no « : reason »
        assert discord.create_message.call_count == 1  # the question alone: nobody is called

    def test_reset_votes_clears_them_and_calls_the_admins(
        self, service, discord, decision, ada, bob
    ):
        service.vote(decision.id, ada, "for")
        service.outbox.drain()
        ends_at = now_utc() + timedelta(days=5)

        change = DecisionChange(
            detail="Le club y va deux jours.", ends_at=ends_at, reset_votes=True
        )
        service.edit(decision.id, change, bob)

        assert (decision.votes, decision.ends_at, decision.edits[0].reset_votes) == (
            [],
            ends_at,
            True,
        )
        assert [c["field"] for c in decision.edits[0].changes] == ["detail", "ends_at"]
        service.outbox.drain()
        answer = discord.create_message.call_args
        assert answer.kwargs["reply_to"] == "msg-1"
        assert f"<@&{ADMIN_ROLE}>" in answer.kwargs["content"]
        assert answer.kwargs["allowed_mentions"] == {"parse": [], "roles": [ADMIN_ROLE]}
        assert _embed(answer)["title"] == "Décision modifiée : Convention"
        assert "votez à nouveau" in _embed(answer)["description"]
        assert "ce qui est décidé, la fin du vote" in _embed(answer)["description"]

    @pytest.mark.parametrize(
        ("change", "field", "code"),
        [
            (DecisionChange(subject=""), "subject", None),
            (DecisionChange(ends_at=now_utc() - timedelta(minutes=1)), "ends_at", None),
            (DecisionChange(ends_at=now_utc() + timedelta(days=31)), "ends_at", None),
            (DecisionChange(votes={}), None, "DECISION_OPEN"),
            (DecisionChange(subject="Autre", reason="Pourquoi"), None, "DECISION_OPEN"),
            (DecisionChange(subject="Convention"), None, "DECISION_UNCHANGED"),
            (DecisionChange(reset_votes=True), None, "DECISION_UNCHANGED"),  # no vote to clear
        ],
    )
    def test_refusals(self, service, decision, bob, change, field, code):
        with pytest.raises(ValidationError) as error:
            service.edit(decision.id, change, bob)
        assert (error.value.field, error.value.code) == (field, code or "VALIDATION_ERROR")
        assert decision.edits == []

    def test_once_its_end_has_come_or_unknown(self, service, decision, bob):
        decision.ends_at = now_utc() - timedelta(seconds=1)
        with pytest.raises(ValidationError) as error:
            service.edit(decision.id, DecisionChange(subject="Autre"), bob)
        assert error.value.code == "DECISION_CLOSED"
        with pytest.raises(NotFoundError):
            service.edit(0, DecisionChange(subject="Autre"), bob)


class TestEditClosed:
    def test_a_corrected_vote_recounts_and_the_new_outcome_is_announced(
        self, service, db_session, discord, closed, ada, bob
    ):
        dan = UserFactory(db_session, name="Dan")
        dan.admin_seen = True  # an admin, as the page lists them
        dan = dan.id
        votes = {ada: "for", bob: "against", dan: "against"}  # Carl's abstention removed

        service.edit(closed.id, _fix(votes, " Bob a voté Contre "), ada)

        assert sorted((v.user_id, v.choice) for v in closed.votes) == sorted(votes.items())
        (edit,) = closed.edits
        assert edit.reason == "Bob a voté Contre"
        corrected = {(v.user_id, v.before, v.after) for v in edit.votes}
        carl = next(v.user_id for v in edit.votes if v.before == "abstain")
        assert corrected == {
            (bob, "for", "against"),
            (carl, "abstain", None),
            (dan, None, "against"),
        }
        assert edit.changes == [{"field": "outcome", "before": "adopted", "after": "rejected"}]
        service.outbox.drain()
        answer = discord.create_message.call_args
        assert answer.kwargs["reply_to"] == "msg-1"
        assert answer.kwargs["allowed_mentions"] == {"parse": [], "roles": []}
        assert answer.kwargs["content"] is None
        assert _embed(answer)["title"] == "Résultat corrigé : Convention"
        assert "Décision actée → **Décision rejetée**" in _embed(answer)["description"]
        assert ": Bob a voté Contre" in _embed(answer)["description"]

    def test_each_announcement_words_its_own_edit_s_result(
        self, service, discord, closed, ada, bob
    ):
        carl = next(v.user_id for v in closed.votes if v.choice == "abstain")
        service.edit(closed.id, _fix({ada: "against", bob: "against", carl: "abstain"}), ada)
        service.edit(closed.id, _fix({ada: "for", bob: "for", carl: "abstain"}), bob)
        service.outbox.drain()  # both sent after the second edit

        first, second = (
            _embed(call)["description"] for call in discord.create_message.call_args_list[-2:]
        )
        assert first.startswith("Décision actée → **Décision rejetée**")
        assert "Pour (" not in first  # its tally is no longer the decision's
        assert second.startswith("Décision rejetée → **Décision actée**")
        assert "Pour (2)" in second

    def test_a_correction_that_keeps_the_outcome_announces_nothing(
        self, service, discord, closed, ada, bob
    ):
        calls = discord.create_message.call_count
        service.edit(closed.id, _fix({ada: "for", bob: "abstain"}), bob)
        service.outbox.drain()
        assert closed.edits[0].changes == []
        assert discord.create_message.call_count == calls
        described = _embed(discord.update_message.call_args)["description"]
        assert ": Vote mal compté" in described

    def test_a_deleted_account_s_vote_is_never_touched(self, service, db_session, closed, ada):
        closed.votes[1].user_id = None  # Bob's account deleted
        db_session.flush()
        service.edit(closed.id, _fix({ada: "against"}), ada)
        assert sorted(v.choice for v in closed.votes if v.user_id is None) == ["for"]

    def test_a_cancelled_one_is_never_corrected(self, service, decision, ada, bob):
        service.vote(decision.id, ada, "for")
        service.cancel(decision.id, ada)
        with pytest.raises(ValidationError) as error:
            service.edit(decision.id, _fix({ada: "against"}), bob)
        assert error.value.code == "DECISION_CANCELLED"
        assert (decision.edits, [v.choice for v in decision.votes]) == ([], ["for"])

    def test_only_an_admin_s_vote_is_added(self, service, db_session, closed, ada, bob):
        member = UserFactory(db_session, name="Membre").id
        votes = {vote.user_id: vote.choice for vote in closed.votes}
        with pytest.raises(ValidationError) as error:
            service.edit(closed.id, _fix({**votes, member: "against"}), ada)
        assert error.value.field == "votes"
        assert member not in {vote.user_id for vote in closed.votes}

    @pytest.mark.parametrize(
        ("change", "field", "code"),
        [
            (DecisionChange(subject="Autre", reason="Pourquoi"), None, "DECISION_CLOSED"),
            (DecisionChange(link="", votes={}, reason="Pourquoi"), None, "DECISION_CLOSED"),
            (DecisionChange(ends_at=now_utc() + timedelta(days=2)), None, "DECISION_CLOSED"),
            (DecisionChange(reset_votes=True), None, "DECISION_CLOSED"),
            (_fix({}, reason=None), "reason", None),
            (_fix({}, reason="  "), "reason", None),
            (_fix({}, reason="x" * 501), "reason", None),
            (_fix({"1": "maybe"}), "votes", None),
            (_fix({"999999999999999999": "for"}), "votes", None),
        ],
    )
    def test_refusals(self, service, closed, bob, change, field, code):
        with pytest.raises(ValidationError) as error:
            service.edit(closed.id, change, bob)
        assert (error.value.field, error.value.code) == (field, code or "VALIDATION_ERROR")
        assert closed.edits == []

    def test_the_same_votes_change_nothing(self, service, closed, ada, bob):
        carl = next(v.user_id for v in closed.votes if v.choice == "abstain")
        with pytest.raises(ValidationError) as error:
            service.edit(closed.id, _fix({ada: "for", bob: "for", carl: "abstain"}), bob)
        assert error.value.code == "DECISION_UNCHANGED"
