"""The gratitude endpoints: /gratitude/campaigns/…, /gratitude/letters/…, /users/<id>/gratitude/."""

from datetime import timedelta

import pytest

from core.utils.timezone import now_utc
from tests.api.conftest import make_jwt_token
from tests.constants import TEST_GM_USER_ID, TEST_REGULAR_USER_ID

CAMPAIGNS = "/api/v1/gratitude/campaigns/"


@pytest.fixture(autouse=True)
def _rolled_back(db_session):
    """Every test writes in the test transaction, rolled back after it."""


def _dates(opened=-1, closes=10):
    now = now_utc()
    return {
        "opens_at": (now + timedelta(days=opened)).isoformat(),
        "closes_at": (now + timedelta(days=closes)).isoformat(),
        "delivers_at": (now + timedelta(days=closes + 1)).isoformat(),
    }


@pytest.fixture
def campaign(db_session, api_client, auth_headers_admin, admin_user, mock_discord_lookups):
    """An open, moderated campaign allowing anonymous letters."""
    response = api_client.post(
        CAMPAIGNS,
        json={"name": "Lettres de gratitude test", "emoji": "🎄", "color": 0xBE2F30, **_dates()},
        headers=auth_headers_admin,
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def _write(api_client, headers, campaign, receiver=TEST_GM_USER_ID, **body):
    return api_client.post(
        f"{CAMPAIGNS}{campaign['id']}/letters/",
        json={"receiver_id": receiver, "message": "Merci pour tout !", **body},
        headers=headers,
    )


class TestCampaigns:
    def test_managed_with_gratitude_manage_only(
        self, api_client, auth_headers_user, regular_user, mock_discord_lookups
    ):
        refused = api_client.post(
            CAMPAIGNS, json={"name": "x", **_dates()}, headers=auth_headers_user
        )
        assert (refused.status_code, refused.get_json()["code"]) == (403, "PERMISSION_REQUIRED")

    def test_created_listed_and_shown_to_members(
        self, api_client, campaign, auth_headers_user, auth_headers_admin, regular_user
    ):
        assert campaign["status"] == "open"
        assert campaign["counts"] == {"pending": 0, "approved": 0, "rejected": 0}

        listed = api_client.get(CAMPAIGNS, headers=auth_headers_user).get_json()
        mine = next(c for c in listed if c["id"] == campaign["id"])
        assert mine["counts"] is None
        page = api_client.get(f"{CAMPAIGNS}{campaign['id']}/", headers=auth_headers_user)
        assert page.status_code == 200
        assert (page.get_json()["my_letters"], page.get_json()["remaining"]) == ([], None)
        me = api_client.get("/api/v1/users/me/", headers=auth_headers_user).get_json()
        assert campaign["id"] in [c["id"] for c in me["gratitude_campaigns"]]

    def test_an_upcoming_campaign_is_hidden_from_members(
        self, api_client, auth_headers_admin, auth_headers_user, admin_user, regular_user
    ):
        upcoming = api_client.post(
            CAMPAIGNS,
            json={"name": "Saint-Valentin test", "max_letters": 1, **_dates(opened=5, closes=9)},
            headers=auth_headers_admin,
        ).get_json()

        hidden = api_client.get(f"{CAMPAIGNS}{upcoming['id']}/", headers=auth_headers_user)
        assert hidden.status_code == 404
        assert upcoming["status"] == "upcoming"

    def test_dates_out_of_order_and_patch_and_delete(
        self, api_client, campaign, auth_headers_admin
    ):
        url = f"{CAMPAIGNS}{campaign['id']}/"
        wrong = api_client.patch(
            url, json={"delivers_at": _dates()["opens_at"]}, headers=auth_headers_admin
        )
        assert (wrong.status_code, wrong.get_json()["code"]) == (400, "INVALID_PERIOD")
        renamed = api_client.patch(url, json={"emoji": "💌"}, headers=auth_headers_admin)
        assert renamed.get_json()["emoji"] == "💌"
        assert api_client.delete(url, headers=auth_headers_admin).status_code == 204


class TestLetters:
    def test_written_moderated_delivered_and_read_anonymously(
        self,
        api_client,
        db_session,
        campaign,
        auth_headers_user,
        auth_headers_gm,
        auth_headers_admin,
        regular_user,
        gm_user,
    ):
        written = _write(api_client, auth_headers_user, campaign, anonymous=True)
        assert written.status_code == 201
        letter = written.get_json()
        assert (letter["status"], letter["giver"]["id"]) == ("pending", TEST_REGULAR_USER_ID)
        twice = _write(api_client, auth_headers_user, campaign)
        assert (twice.status_code, twice.get_json()["code"]) == (409, "LETTER_ALREADY_WRITTEN")

        pending = api_client.get(
            f"{CAMPAIGNS}{campaign['id']}/letters/?status=pending", headers=auth_headers_admin
        ).get_json()
        assert [item["id"] for item in pending["items"]] == [letter["id"]]
        assert pending["items"][0]["giver"]["id"] == TEST_REGULAR_USER_ID
        approved = api_client.post(
            f"/api/v1/gratitude/letters/{letter['id']}/approve/", headers=auth_headers_admin
        )
        assert approved.get_json()["status"] == "approved"

        early = api_client.post(
            f"{CAMPAIGNS}{campaign['id']}/deliver/", headers=auth_headers_admin
        )
        assert (early.status_code, early.get_json()["code"]) == (400, "CAMPAIGN_NOT_CLOSED")
        api_client.patch(
            f"{CAMPAIGNS}{campaign['id']}/",
            json={"closes_at": (now_utc() - timedelta(hours=1)).isoformat()},
            headers=auth_headers_admin,
        )
        delivered = api_client.post(
            f"{CAMPAIGNS}{campaign['id']}/deliver/", headers=auth_headers_admin
        )
        assert delivered.get_json()["status"] == "delivered"

        received = api_client.get(
            f"/api/v1/users/{TEST_GM_USER_ID}/gratitude/", headers=auth_headers_gm
        ).get_json()
        mine = next(item for item in received if item["id"] == letter["id"])
        assert (mine["giver"], mine["anonymous"]) == (None, True)
        unseen = api_client.get(
            "/api/v1/users/me/kudos/unseen/", headers=auth_headers_gm
        ).get_json()
        toast = next(item for item in unseen["items"] if item["id"] == letter["id"])
        assert toast["giver"] is None and toast["campaign"]["id"] == campaign["id"]
        private = api_client.get(
            f"/api/v1/users/{TEST_GM_USER_ID}/gratitude/", headers=auth_headers_user
        )
        assert (private.status_code, private.get_json()["code"]) == (403, "KUDOS_PRIVATE")

    def test_rewritten_and_withdrawn_by_its_writer_only(
        self, api_client, campaign, auth_headers_user, auth_headers_gm, regular_user, gm_user
    ):
        letter = _write(api_client, auth_headers_user, campaign).get_json()
        url = f"/api/v1/gratitude/letters/{letter['id']}/"

        assert (
            api_client.patch(url, json={"message": "x"}, headers=auth_headers_gm).status_code
            == 404
        )
        rewritten = api_client.patch(
            url, json={"message": "Merci encore", "anonymous": True}, headers=auth_headers_user
        )
        assert (rewritten.get_json()["message"], rewritten.get_json()["anonymous"]) == (
            "Merci encore",
            True,
        )
        empty = api_client.patch(url, json={"message": " "}, headers=auth_headers_user)
        assert empty.get_json()["code"] == "MESSAGE_REQUIRED"
        assert api_client.delete(url, headers=auth_headers_user).status_code == 204

    def test_refused_while_viewing_as_the_member(
        self, test_app, api_client, campaign, regular_user, admin_user
    ):
        token = make_jwt_token(
            test_app,
            TEST_REGULAR_USER_ID,
            act={"sub": admin_user.id, "name": admin_user.name},
        )
        response = _write(api_client, {"Authorization": f"Bearer {token}"}, campaign)
        assert (response.status_code, response.get_json()["code"]) == (403, "VIEWING_AS")

    def test_every_pending_letter_approved_at_once(
        self,
        api_client,
        campaign,
        auth_headers_user,
        auth_headers_gm,
        auth_headers_admin,
        regular_user,
        gm_user,
    ):
        _write(api_client, auth_headers_user, campaign)
        _write(api_client, auth_headers_gm, campaign, receiver=TEST_REGULAR_USER_ID)
        url = f"{CAMPAIGNS}{campaign['id']}/approve-pending/"

        refused = api_client.post(url, headers=auth_headers_user)
        assert (refused.status_code, refused.get_json()["code"]) == (403, "PERMISSION_REQUIRED")
        approved = api_client.post(url, headers=auth_headers_admin)
        assert (approved.status_code, approved.get_json()) == (200, {"approved": 2})

        shown = api_client.get(f"{CAMPAIGNS}{campaign['id']}/", headers=auth_headers_admin)
        assert shown.get_json()["counts"] == {"pending": 0, "approved": 2, "rejected": 0}
        missing = api_client.post(
            f"{CAMPAIGNS}424242/approve-pending/", headers=auth_headers_admin
        )
        assert missing.status_code == 404
