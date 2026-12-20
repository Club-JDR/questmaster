"""The admins' decisions endpoint: /decisions/"""

from datetime import timedelta

import pytest

from core.models import Decision, DecisionVote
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


def test_admins_only(api_client, player_headers):
    refused = api_client.get(URL, headers=player_headers)
    assert (refused.status_code, refused.get_json()["code"]) == (403, "ADMIN_REQUIRED")
    assert api_client.get(URL).status_code == 403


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
    assert (new["majority"], new["closes_early"]) == ("two_thirds", True)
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
