"""Tests for the membership endpoints (joining, HelloAsso webhook, tiers, admin list)."""

from unittest.mock import Mock, patch

import jwt
import pytest

from config.constants import BADGE_CAMPAIGN_ID, INFRACTION_SEVERITY_WARNING
from core.client.helloasso import HelloAssoClient
from core.exceptions import RateLimitedError
from core.models import MembershipTier
from qm.api import memberships
from tests.api.conftest import make_jwt_token
from tests.factories import InfractionFactory, UserFactory, UserTrophyFactory

SEASON = 2099
IDENTITY = {
    "first_name": "Ada",
    "last_name": "Lovelace",
    "email": "ada@example.org",
    "accepts_rules": True,
}


@pytest.fixture(autouse=True)
def fixed_season():
    """A season the dev database never holds."""
    with (
        patch("core.services.membership.current_season", return_value=SEASON),
        patch("qm.api.memberships.current_season", return_value=SEASON),
    ):
        yield


@pytest.fixture
def helloasso():
    """The module service's HelloAsso client, mocked."""
    client = Mock(spec=HelloAssoClient)
    client.create_checkout_intent.return_value = {"id": 7001, "redirectUrl": "https://ha/pay"}
    client.get_checkout_intent.return_value = {"id": 7001, "metadata": {}}
    with patch.object(memberships.membership_service, "_helloasso", client):
        yield client


@pytest.fixture
def tier(db_session):
    """The season's open tier."""
    tier = MembershipTier(season=SEASON, label="Adhésion", price_cents=1500, discord_role_id="9")
    db_session.add(tier)
    db_session.flush()
    return tier


@pytest.fixture
def player_api(test_app, api_client, db_session, mock_discord_lookups):
    """A member with a campaign badge, and their auth headers."""
    user = UserFactory(db_session)
    UserTrophyFactory(db_session, user_id=user.id, trophy_id=BADGE_CAMPAIGN_ID)
    token = make_jwt_token(test_app, user.id)
    return user, {"Authorization": f"Bearer {token}"}


class TestOwnMembership:
    def test_requires_login(self, api_client):
        assert api_client.get("/api/v1/memberships/me/").status_code == 403

    def test_overview(self, api_client, helloasso, tier, player_api):
        _user, headers = player_api

        body = api_client.get("/api/v1/memberships/me/", headers=headers).get_json()

        assert body["season"] == SEASON
        assert body["tier"]["price_cents"] == 1500
        assert body["membership"] is None
        assert body["reasons"] == []
        assert body["donation_max_cents"] > 0
        assert "rules_url" in body["tier"]

    def test_reasons(self, api_client, db_session, helloasso, tier, player_api):
        user, headers = player_api
        InfractionFactory(db_session, user_id=user.id, severity=INFRACTION_SEVERITY_WARNING)

        body = api_client.get("/api/v1/memberships/me/", headers=headers).get_json()

        assert body["reasons"] == ["RECENT_INFRACTION"]


class TestCheckout:
    def test_returns_helloasso_page(self, api_client, helloasso, tier, player_api):
        _user, headers = player_api

        response = api_client.post(
            "/api/v1/memberships/me/checkout/", json=IDENTITY, headers=headers
        )

        assert response.status_code == 200
        assert response.get_json() == {"redirect_url": "https://ha/pay"}

    def test_donation_and_refused_rules(self, api_client, helloasso, tier, player_api):
        _user, headers = player_api
        url = "/api/v1/memberships/me/checkout/"

        refused = api_client.post(url, json={**IDENTITY, "accepts_rules": False}, headers=headers)
        assert refused.status_code == 400
        assert refused.get_json()["details"]["field"] == "accepts_rules"

        api_client.post(url, json={**IDENTITY, "donation_cents": 1000}, headers=headers)
        assert helloasso.create_checkout_intent.call_args.args[0].amount_cents == 2500

    def test_invalid_identity(self, api_client, helloasso, tier, player_api):
        _user, headers = player_api

        response = api_client.post(
            "/api/v1/memberships/me/checkout/", json={**IDENTITY, "email": "x"}, headers=headers
        )

        assert response.status_code == 400

    def test_not_eligible(
        self, test_app, api_client, db_session, helloasso, tier, mock_discord_lookups
    ):
        user = UserFactory(db_session)
        headers = {"Authorization": f"Bearer {make_jwt_token(test_app, user.id)}"}

        response = api_client.post(
            "/api/v1/memberships/me/checkout/", json=IDENTITY, headers=headers
        )

        assert response.status_code == 409
        body = response.get_json()
        assert body["code"] == "MEMBERSHIP_NOT_ELIGIBLE"
        assert body["details"]["reasons"] == ["NO_BADGE"]

    def test_closed(self, api_client, helloasso, player_api):
        _user, headers = player_api

        response = api_client.post(
            "/api/v1/memberships/me/checkout/", json=IDENTITY, headers=headers
        )

        assert response.get_json()["code"] == "MEMBERSHIP_CLOSED"

    def test_refused_while_viewing_as(self, test_app, api_client, helloasso, tier, player_api):
        user, _headers = player_api
        claims = jwt.decode(
            make_jwt_token(test_app, user.id),
            test_app.config["JWT_SECRET_KEY"],
            algorithms=[test_app.config["JWT_ALGORITHM"]],
        )
        claims["act"] = {"sub": "1", "name": "Admin"}
        token = jwt.encode(
            claims, test_app.config["JWT_SECRET_KEY"], algorithm=test_app.config["JWT_ALGORITHM"]
        )

        response = api_client.post(
            "/api/v1/memberships/me/checkout/",
            json=IDENTITY,
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 403
        assert response.get_json()["code"] == "VIEWING_AS"
        helloasso.create_checkout_intent.assert_not_called()

    def test_confirm_on_return(self, api_client, helloasso, tier, player_api):
        _user, headers = player_api
        api_client.post("/api/v1/memberships/me/checkout/", json=IDENTITY, headers=headers)
        membership_id = api_client.get("/api/v1/memberships/me/", headers=headers).get_json()[
            "membership"
        ]["id"]
        helloasso.get_checkout_intent.return_value = {
            "id": 7001,
            "metadata": {"membership_id": str(membership_id)},
            "order": {"id": 1, "payments": [{"state": "Authorized"}]},
        }

        response = api_client.post(
            "/api/v1/memberships/me/checkout/7001/confirm/", headers=headers
        )

        assert response.status_code == 200
        assert response.get_json()["status"] == "active"

    def test_confirm_someone_elses_checkout(self, api_client, helloasso, auth_headers_user):
        response = api_client.post(
            "/api/v1/memberships/me/checkout/7001/confirm/", headers=auth_headers_user
        )

        assert response.status_code == 404


class TestWebhook:
    def test_anonymous_and_re_reads(self, api_client, helloasso, tier, player_api):
        _user, headers = player_api
        api_client.post("/api/v1/memberships/me/checkout/", json=IDENTITY, headers=headers)

        response = api_client.post(
            "/api/v1/webhooks/helloasso/",
            json={"eventType": "Order", "data": {"checkoutIntentId": 7001}},
        )

        assert response.status_code == 200
        helloasso.get_checkout_intent.assert_called_once_with(7001)

    def test_garbage_body(self, api_client, helloasso):
        response = api_client.post("/api/v1/webhooks/helloasso/", data="nope")

        assert response.status_code == 200
        helloasso.get_checkout_intent.assert_not_called()

    def test_counted_per_client_address(self, api_client, helloasso):
        with patch(
            "core.services.membership.RateLimitService.hit_from_address",
            side_effect=RateLimitedError("Too many requests.", retry_after=30),
        ) as hit:
            response = api_client.post(
                "/api/v1/webhooks/helloasso/",
                json={"data": {"checkoutIntentId": 7001}},
                environ_base={"REMOTE_ADDR": "203.0.113.7"},
            )

        assert response.status_code == 429
        assert response.headers["Retry-After"] == "30"
        assert hit.call_args.args[1] == "203.0.113.7"
        helloasso.get_checkout_intent.assert_not_called()


class TestAdmin:
    def test_tiers_need_the_permission(self, api_client, auth_headers_user):
        assert (
            api_client.get("/api/v1/membership-tiers/", headers=auth_headers_user).status_code
            == 403
        )

    def test_create_and_update_tier(self, api_client, db_session, admin_api):
        client, headers = admin_api

        created = client.post(
            "/api/v1/membership-tiers/",
            json={"season": SEASON, "price_cents": 1200},
            headers=headers,
        )
        assert created.status_code == 201
        tier = created.get_json()
        assert (tier["label"], tier["has_discord_role"]) == ("Adhésion", False)

        updated = client.patch(
            f"/api/v1/membership-tiers/{tier['id']}/",
            json={"is_active": False, "season": 2000, "description": "- **Vote** à l'AG"},
            headers=headers,
        ).get_json()
        assert (updated["is_active"], updated["season"]) == (False, SEASON)
        assert updated["description"] == "- **Vote** à l'AG"
        assert "<strong>Vote</strong>" in updated["description_html"]

        described = client.post(
            "/api/v1/membership-tiers/",
            json={
                "season": SEASON,
                "price_cents": 1200,
                "label": "Soutien",
                "description": "x",
                "rules_url": "https://discord.com/channels/1/2/3",
            },
            headers=headers,
        ).get_json()
        assert described["description"] == "x"
        assert described["rules_url"] == "https://discord.com/channels/1/2/3"

    def test_list_memberships(self, api_client, helloasso, tier, player_api, admin_api):
        _user, headers = player_api
        api_client.post("/api/v1/memberships/me/checkout/", json=IDENTITY, headers=headers)
        client, admin_headers = admin_api

        body = client.get("/api/v1/memberships/?status=pending", headers=admin_headers).get_json()

        assert body["season"] == SEASON
        assert [m["last_name"] for m in body["items"]] == ["Lovelace"]

    def test_export_csv(self, api_client, helloasso, tier, player_api, admin_api):
        _user, headers = player_api
        api_client.post(
            "/api/v1/memberships/me/checkout/",
            json={**IDENTITY, "last_name": "=HYPERLINK(1)", "donation_cents": 500},
            headers=headers,
        )
        client, admin_headers = admin_api

        response = client.get(
            f"/api/v1/memberships/export/?season={SEASON}", headers=admin_headers
        )

        assert response.status_code == 200
        assert response.mimetype == "text/csv"
        assert f'filename="adherents-{SEASON}.csv"' in response.headers["Content-Disposition"]
        text = response.get_data(as_text=True)
        assert text.startswith("﻿Nom;Prénom;E-mail")
        header, line = text.lstrip("﻿").splitlines()
        cells = line.split(";")
        # A member-typed formula stays text; the pending payment counts for nothing yet.
        assert cells[:3] == ["'=HYPERLINK(1)", "Ada", "ada@example.org"]
        assert cells[6:] == ["Paiement en attente", "", "", "0,00", "0,00"]

    def test_export_needs_the_permission(self, api_client, auth_headers_user):
        response = api_client.get("/api/v1/memberships/export/", headers=auth_headers_user)
        assert response.status_code == 403

    def test_add_by_hand_then_correct(self, api_client, tier, player_api, admin_api):
        user, _headers = player_api
        client, headers = admin_api

        created = client.post(
            "/api/v1/memberships/",
            json={
                "season": SEASON,
                "user_id": user.id,
                "first_name": "Ada",
                "last_name": "Lovelace",
                "email": "ada@example.org",
                "amount_cents": 1500,
                "method": "cash",
            },
            headers=headers,
        )
        assert created.status_code == 201
        membership = created.get_json()
        assert (membership["status"], membership["payment_method"]) == ("active", "cash")

        updated = client.patch(
            f"/api/v1/memberships/{membership['id']}/",
            json={"email": "ada@new.org", "status": "cancelled"},
            headers=headers,
        ).get_json()
        assert (updated["email"], updated["status"]) == ("ada@new.org", "cancelled")

        refused = client.patch(
            f"/api/v1/memberships/{membership['id']}/", json={"status": "pending"}, headers=headers
        )
        assert refused.status_code == 400

    def test_add_needs_a_tier(self, api_client, admin_api):
        client, headers = admin_api

        response = client.post(
            "/api/v1/memberships/",
            json={
                "season": SEASON,
                "first_name": "Ada",
                "last_name": "Lovelace",
                "email": "ada@example.org",
                "amount_cents": 1500,
                "method": "cheque",
            },
            headers=headers,
        )

        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "season"

    def test_add_and_edit_need_the_permission(self, api_client, auth_headers_user):
        assert (
            api_client.post("/api/v1/memberships/", json={}, headers=auth_headers_user).status_code
            == 403
        )
        assert (
            api_client.patch(
                "/api/v1/memberships/1/", json={}, headers=auth_headers_user
            ).status_code
            == 403
        )
