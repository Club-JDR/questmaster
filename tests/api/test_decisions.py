"""The admins' decisions endpoint: /decisions/"""

from datetime import timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from core.models import AppSetting, Decision, DecisionVote
from core.utils.timezone import now_utc
from tests.constants import TEST_ADMIN_USER_ID
from tests.factories import UserFactory

URL = "/api/v1/decisions/"


def _decision(db_session, subject, **fields):
    decision = Decision(
        subject=subject,
        detail="On y va.",
        ends_at=now_utc() + timedelta(days=3),
        created_by_id=TEST_ADMIN_USER_ID,
        majority="two_thirds",
        closes_early=True,
        **fields,
    )
    db_session.add(decision)
    db_session.flush()
    return decision


@pytest.fixture
def emptied(db_session):
    db_session.query(Decision).delete()


@pytest.mark.parametrize(("method", "url"), [("get", URL), ("post", URL), ("put", f"{URL}1/")])
def test_admins_only(api_client, player_headers, method, url):
    refused = getattr(api_client, method)(url, headers=player_headers, json={})
    assert (refused.status_code, refused.get_json()["code"]) == (403, "ADMIN_REQUIRED")
    assert getattr(api_client, method)(url, json={}).status_code == 403


@pytest.fixture
def channel(test_app, monkeypatch, db_session):
    db_session.query(AppSetting).filter(AppSetting.key == "DECISIONS_CHANNEL_ID").delete()
    monkeypatch.setitem(test_app.config, "DECISIONS_CHANNEL_ID", "910000000000000001")


def test_asked_from_questmaster_ends_on_paris_time(admin_api, emptied, channel):
    client, headers = admin_api
    end = (now_utc() + timedelta(days=3)).astimezone(ZoneInfo("Europe/Paris"))
    body = {
        "subject": "Convention",
        "detail": "On y va.",
        "ends_at": end.strftime("%Y-%m-%dT%H:%M"),
    }

    created = client.post(URL, headers=headers, json=body)

    assert created.status_code == 201
    decision = created.get_json()
    assert (decision["subject"], decision["outcome"], decision["edits"]) == (
        "Convention",
        None,
        [],
    )
    assert decision["created_by"]["id"] == TEST_ADMIN_USER_ID
    assert decision["ends_at"].startswith(end.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M"))


def test_asking_refused_by_its_field(admin_api, emptied, channel):
    client, headers = admin_api
    body = {"subject": " ", "detail": "On y va.", "ends_at": "2020-01-01T10:00"}
    refused = client.post(URL, headers=headers, json=body)
    assert (refused.status_code, refused.get_json()["code"]) == (400, "VALIDATION_ERROR")


def test_a_closed_one_s_votes_corrected_by_any_admin_with_a_reason_kept(
    admin_api, db_session, emptied, channel
):
    client, headers = admin_api
    other = UserFactory(db_session).id
    decision = _decision(db_session, "Logo", outcome="adopted", closed_at=now_utc())
    decision.created_by_id = other
    decision.votes = [DecisionVote(user_id=other, choice="for")]
    db_session.commit()
    body = {"reason": "Vote mal compté", "votes": [{"user_id": other, "choice": "against"}]}

    edited = client.put(f"{URL}{decision.id}/", headers=headers, json=body).get_json()

    assert edited["outcome"] == "no_quorum"  # 1 vote against, 3 needed
    (edit,) = edited["edits"]
    assert (edit["user"]["id"], edit["reason"], edit["reset_votes"]) == (
        TEST_ADMIN_USER_ID,
        "Vote mal compté",
        False,
    )
    assert edit["changes"] == [{"field": "outcome", "before": "adopted", "after": "no_quorum"}]
    assert [(v["user"]["id"], v["before"], v["after"]) for v in edit["votes"]] == [
        (other, "for", "against")
    ]
    listed = client.get(URL, headers=headers).get_json()["items"][0]
    assert listed["edits"] == edited["edits"]


def test_an_open_one_is_edited_without_a_reason(admin_api, db_session, emptied, channel):
    client, headers = admin_api
    decision = _decision(db_session, "Ouverte")
    db_session.commit()
    edited = client.put(f"{URL}{decision.id}/", headers=headers, json={"subject": "Ouverte !"})
    assert edited.status_code == 200
    assert (edited.get_json()["subject"], edited.get_json()["edits"][0]["reason"]) == (
        "Ouverte !",
        None,
    )


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"subject": "Ouverte"}, "DECISION_UNCHANGED"),
        ({"votes": []}, "DECISION_OPEN"),
        ({"reason": "Pourquoi", "subject": "Autre"}, "DECISION_OPEN"),
        ({"subject": " "}, "VALIDATION_ERROR"),
    ],
)
def test_editing_refused_by_its_code(admin_api, db_session, emptied, body, code):
    client, headers = admin_api
    decision = _decision(db_session, "Ouverte")
    db_session.commit()
    refused = client.put(f"{URL}{decision.id}/", headers=headers, json=body)
    assert (refused.status_code, refused.get_json()["code"]) == (400, code)
    assert client.put(f"{URL}0/", headers=headers, json=body).status_code == 404


def test_lists_the_latest_first_with_the_votes_by_name(admin_api, db_session, test_app, emptied):
    client, headers = admin_api
    old = _decision(db_session, "Ancienne", outcome="adopted", closed_at=now_utc(), channel_id="1")
    old.message_id = "2"
    old.votes = [
        DecisionVote(user_id=TEST_ADMIN_USER_ID, choice="for"),
        DecisionVote(user_id=None, choice="against"),
    ]
    _decision(db_session, "Nouvelle")
    db_session.commit()

    body = client.get(URL, headers=headers).get_json()

    assert (body["total"], [d["subject"] for d in body["items"]]) == (2, ["Nouvelle", "Ancienne"])
    new, closed = body["items"]
    assert (new["outcome"], new["closed_at"], new["message_url"], new["votes"]) == (
        None,
        None,
        None,
        [],
    )
    assert (new["majority"], new["min_votes"], new["closes_early"]) == ("two_thirds", 3, True)
    assert closed["created_by"]["id"] == TEST_ADMIN_USER_ID
    assert closed["message_url"].endswith("/1/2")
    voters = [(vote["user"] and vote["user"]["id"], vote["choice"]) for vote in closed["votes"]]
    assert voters == [(TEST_ADMIN_USER_ID, "for"), (None, "against")]


def test_pages_without_a_query_per_row(admin_api, db_session, count_queries, emptied):
    client, headers = admin_api

    def listed():
        with count_queries() as queries:
            assert client.get(URL, headers=headers).status_code == 200
        return len(queries)

    def voted(subject):
        decision = _decision(db_session, subject)
        decision.votes = [DecisionVote(user_id=UserFactory(db_session).id, choice="for")]
        db_session.commit()

    voted("a")
    listed()  # what is cached is cached
    voted("b")
    few = listed()
    for subject in "cde":
        voted(subject)
    assert listed() == few
    assert len(client.get(f"{URL}?per_page=2", headers=headers).get_json()["items"]) == 2
