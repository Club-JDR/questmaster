"""Tests for DecisionInteractionService: ``/decision``, its form and its message's buttons."""

from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

from core.models import Decision, DiscordTask
from core.services.decision import DecisionService
from core.services.decision_interaction import (
    MSG_CLOSED,
    MSG_CONFIRM_CANCEL,
    MSG_CONFIRM_CLOSE,
    MSG_DONE_CANCEL,
    MSG_DONE_CLOSE,
    MSG_GONE,
    MSG_NO_CHANNEL,
    MSG_NOT_ADMIN,
    MSG_NOT_AUTHOR,
    MSG_UNKNOWN,
    DecisionInteractionService,
)
from core.services.discord_outbox import DiscordOutboxService
from core.utils.timezone import now_utc, to_local
from tests.factories import UserFactory

CHANNEL, ADMIN_ROLE = "910000000000000001", "910000000000000002"
COMMAND, CLICK, FORM = 2, 3, 5
MESSAGE, UPDATE, MODAL = 4, 7, 9


@pytest.fixture
def service(test_app, db_session, monkeypatch):
    monkeypatch.setitem(test_app.config, "DECISIONS_CHANNEL_ID", CHANNEL)
    monkeypatch.setitem(test_app.config, "DISCORD_ADMIN_ROLE_ID", ADMIN_ROLE)
    db_session.query(DiscordTask).delete()
    db_session.query(Decision).delete()
    outbox = DiscordOutboxService(discord_service=Mock())
    return DecisionInteractionService(decision_service=DecisionService(outbox=outbox))


@pytest.fixture
def ada(db_session):
    return UserFactory(db_session, name="Ada").id


@pytest.fixture
def bob(db_session):
    return UserFactory(db_session, name="Bob").id


def _payload(kind, user_id, custom_id=None, roles=(ADMIN_ROLE,), **fields):
    data = {"custom_id": custom_id} if custom_id else {"name": "decision", "type": 1}
    inputs = [{"type": 18, "component": {"custom_id": k, "value": v}} for k, v in fields.items()]
    return {
        "type": kind,
        "member": {"user": {"id": user_id, "username": "x"}, "roles": list(roles)},
        "data": {**data, "components": inputs},
    }


def _end(days=3):
    return to_local(now_utc() + timedelta(days=days)).strftime("%d/%m/%Y %H:%M")


def _send(service, user_id, **changes):
    fields = {"subject": "Convention", "detail": "On y va.", "link": "", "end": _end(), **changes}
    return service.handle(_payload(FORM, user_id, "decision:new:0", **fields))


@pytest.fixture
def decision(service, ada, db_session):
    _send(service, ada)
    return db_session.query(Decision).one()


def _click(service, user_id, action, decision):
    return service.handle(_payload(CLICK, user_id, f"decision:{action}:{decision.id}"))


def _said(answer):
    assert (answer["type"], answer["data"]["flags"]) == (MESSAGE, 64)
    return answer["data"]["content"]


def test_only_handles_the_decisions(service):
    assert service.handles(_payload(COMMAND, "1"))
    assert service.handles(_payload(CLICK, "1", "decision:for:1"))
    assert not service.handles({"type": COMMAND, "data": {"name": "todo"}})
    assert not service.handles({"type": CLICK, "data": {"custom_id": "todo:take:1"}})
    assert not service.handles({"type": 1})


@pytest.mark.parametrize(
    ("kind", "custom_id"), [(COMMAND, None), (FORM, "decision:new:0"), (CLICK, "decision:for:1")]
)
def test_everything_needs_the_admin_role(service, ada, kind, custom_id):
    assert _said(service.handle(_payload(kind, ada, custom_id, roles=("1",)))) == MSG_NOT_ADMIN


def test_the_command_opens_a_form_ending_in_three_days(service, ada):
    answer = service.handle(_payload(COMMAND, ada))
    assert answer["type"] == MODAL
    fields = {f["component"]["custom_id"]: f["component"] for f in answer["data"]["components"]}
    assert list(fields) == ["subject", "detail", "link", "end"]
    assert [f["required"] for f in fields.values()] == [True, True, False, True]
    assert all(len(f["label"]) <= 45 for f in answer["data"]["components"])
    proposed = datetime.strptime(fields["end"]["value"], "%d/%m/%Y %H:%M")
    expected = to_local(now_utc() + timedelta(days=3)).replace(tzinfo=None)
    assert abs(proposed - expected) < timedelta(minutes=2)


def test_nothing_opens_without_a_channel(service, ada, test_app, monkeypatch):
    monkeypatch.setitem(test_app.config, "DECISIONS_CHANNEL_ID", None)
    assert _said(service.handle(_payload(COMMAND, ada))) == MSG_NO_CHANNEL
    assert _said(_send(service, ada)) == MSG_NO_CHANNEL


def test_the_form_asks_for_the_decision(service, ada, db_session):
    assert f"<#{CHANNEL}>" in _said(_send(service, ada))
    decision = db_session.query(Decision).one()
    assert (decision.subject, decision.created_by_id, decision.link) == ("Convention", ada, None)
    assert to_local(decision.ends_at).strftime("%d/%m/%Y %H:%M") == _end()


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"end": "demain"}, "JJ/MM/AAAA"),
        ({"end": _end(days=0)}, "24 heures"),
        ({"end": _end(days=31)}, "30 jours"),
        ({"link": "ftp://x"}, "https://"),
        ({"subject": " "}, "sujet"),
    ],
)
def test_a_refused_form_gives_the_text_back(service, ada, db_session, changes, why):
    said = _said(_send(service, ada, **changes))
    assert why in said
    assert "On y va." in said
    assert db_session.query(Decision).count() == 0


def test_a_click_votes_and_updates_the_message(service, decision, bob):
    answer = _click(service, bob, "for", decision)
    assert answer["type"] == UPDATE
    assert f"**Pour (1)** : <@{bob}>" in answer["data"]["embeds"][0]["description"]
    answer = _click(service, bob, "abstain", decision)
    assert f"**NSPP (1)** : <@{bob}>" in answer["data"]["embeds"][0]["description"]


@pytest.mark.parametrize(
    ("action", "question", "done", "outcome"),
    [
        ("close", MSG_CONFIRM_CLOSE, MSG_DONE_CLOSE, "no_quorum"),
        ("cancel", MSG_CONFIRM_CANCEL, MSG_DONE_CANCEL, "cancelled"),
    ],
)
def test_its_author_confirms_before_ending_it(
    service, decision, ada, bob, action, question, done, outcome
):
    for step in (action, f"{action}-yes"):
        assert _said(_click(service, bob, step, decision)) == MSG_NOT_AUTHOR

    asked = _click(service, ada, action, decision)
    assert (_said(asked), decision.outcome) == (question, None)
    confirm = asked["data"]["components"][0]["components"][0]["custom_id"]
    answer = service.handle(_payload(CLICK, ada, confirm))
    assert answer == {"type": UPDATE, "data": {"content": done, "components": []}}
    assert decision.outcome == outcome
    assert _said(_click(service, ada, "for", decision)) == MSG_CLOSED


def test_unknown_decision_or_action(service, decision, ada):
    assert _said(service.handle(_payload(CLICK, ada, "decision:for:0"))) == MSG_GONE
    assert _said(_click(service, ada, "other", decision)) == MSG_UNKNOWN
    assert _said(service.handle(_payload(FORM, ada, "decision:for:1"))) == MSG_UNKNOWN
