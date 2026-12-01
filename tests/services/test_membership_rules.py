"""Tests for MembershipService's edges: the season's year, tiers' rules, the payer's
identity, HelloAsso's configuration and its answers without an order."""

from datetime import datetime, timezone
from unittest.mock import Mock, patch

import pytest

from config.constants import BADGE_OS_ID, MEMBERSHIP_STATUS_PENDING
from core.client.helloasso import HelloAssoClient
from core.exceptions import NotFoundError, PaymentProviderError, ValidationError
from core.models import MembershipTier
from core.services.discord_outbox import DiscordOutboxService
from core.services.membership import (
    CheckoutChoices,
    MemberIdentity,
    MembershipService,
    current_season,
)
from tests.factories import UserFactory, UserTrophyFactory

SEASON = 2099  # never a real season of the dev database
IDENTITY = MemberIdentity(first_name="Ada", last_name="Lovelace", email="ada@example.org")
ACCEPTED = CheckoutChoices(accepts_rules=True)


@pytest.fixture(autouse=True)
def fixed_season():
    """Make the current season one the dev database never holds."""
    with patch("core.services.membership.current_season", return_value=SEASON):
        yield


@pytest.fixture
def helloasso():
    """A HelloAsso client mock: intent 9001 created."""
    client = Mock(spec=HelloAssoClient)
    client.create_checkout_intent.return_value = {"id": 9001, "redirectUrl": "https://ha/pay"}
    return client


@pytest.fixture
def service(helloasso, mock_discord):
    """A MembershipService on the HelloAsso mock and a mocked Discord outbox."""
    return MembershipService(
        helloasso=helloasso, outbox=DiscordOutboxService(discord_service=mock_discord)
    )


@pytest.fixture
def tier(db_session):
    """The season's open tier, its Discord role already created."""
    tier = MembershipTier(season=SEASON, label="Adhésion", price_cents=1500, discord_role_id="77")
    db_session.add(tier)
    db_session.flush()
    return tier


@pytest.fixture
def player(db_session):
    """A member who already played (one one-shot badge)."""
    user = UserFactory(db_session)
    UserTrophyFactory(db_session, user_id=user.id, trophy_id=BADGE_OS_ID)
    return user


class TestCurrentSeason:
    @pytest.mark.parametrize(
        ("instant", "season"),
        [
            (datetime(2026, 12, 31, 22, 30, tzinfo=timezone.utc), 2026),
            # 00:30 in Paris: the new year has started there.
            (datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc), 2027),
        ],
    )
    def test_the_year_in_the_clubs_timezone(self, instant, season):
        with patch("core.services.membership.now_utc", return_value=instant):
            assert current_season() == season


class TestTierRules:
    @pytest.mark.parametrize(
        ("season", "price", "label", "field"),
        [
            (1999, 1500, None, "season"),
            (2101, 1500, None, "season"),
            (SEASON, 0, None, "price_cents"),
            (SEASON, -100, None, "price_cents"),
            (SEASON, 1500, "   ", "label"),
            (SEASON, 1500, "x" * 129, "label"),
        ],
    )
    def test_a_tier_needs_a_year_a_price_and_a_label(self, service, season, price, label, field):
        with pytest.raises(ValidationError) as exc:
            service.create_tier(season, price, label)

        assert exc.value.details["field"] == field

    def test_a_tier_is_renamed_trimmed(self, service, tier):
        assert service.update_tier(tier.id, {"label": "  Adhésion soutien "}).label == (
            "Adhésion soutien"
        )

    @pytest.mark.parametrize(
        ("data", "field"),
        [
            ({"price_cents": 0}, "price_cents"),
            ({"label": ""}, "label"),
            ({"label": None}, "label"),
        ],
    )
    def test_an_update_keeps_the_same_rules(self, service, tier, data, field):
        with pytest.raises(ValidationError) as exc:
            service.update_tier(tier.id, data)

        assert exc.value.details["field"] == field
        assert (tier.price_cents, tier.label) == (1500, "Adhésion")

    def test_an_unknown_tier_is_not_found(self, service):
        with pytest.raises(NotFoundError):
            service.update_tier(424242, {"price_cents": 2000})

    def test_tiers_are_listed_newest_season_first(self, db_session, service, tier):
        upcoming = MembershipTier(season=SEASON + 1, label="Adhésion", price_cents=1800)
        db_session.add(upcoming)
        db_session.flush()

        assert service.list_tiers()[:2] == [upcoming, tier]


class TestOffer:
    def test_no_offer_without_an_open_tier(self, service):
        assert service.current_offer() is None

    def test_active_members_of_the_current_season_by_default(self, service):
        with patch.object(service.repo, "count_active", return_value=3) as count:
            assert service.count_active() == 3

        count.assert_called_once_with(SEASON)


class TestPayerIdentity:
    @pytest.mark.parametrize(
        ("identity", "field"),
        [
            (
                MemberIdentity(first_name="  ", last_name="Lovelace", email="ada@example.org"),
                "first_name",
            ),
            (
                MemberIdentity(first_name="Ada", last_name="x" * 129, email="ada@example.org"),
                "last_name",
            ),
            (
                MemberIdentity(first_name="Ada", last_name=None, email="ada@example.org"),
                "last_name",
            ),
        ],
    )
    def test_names_are_required_and_bounded(
        self, service, helloasso, tier, player, identity, field
    ):
        with pytest.raises(ValidationError) as exc:
            service.start_checkout(player.id, identity, ACCEPTED)

        assert exc.value.details["field"] == field
        helloasso.create_checkout_intent.assert_not_called()

    def test_the_payer_field_named_after_other_refusals(self, service, helloasso, tier, player):
        helloasso.create_checkout_intent.side_effect = PaymentProviderError(
            "HelloAsso answered 400",
            status_code=400,
            provider_errors=[
                {"code": "AmountInvalid", "message": "Le montant est invalide"},
                {"code": "ArgumentInvalid", "message": "Le champ prénom est invalide"},
            ],
        )

        with pytest.raises(ValidationError) as exc:
            service.start_checkout(player.id, IDENTITY, ACCEPTED)

        assert exc.value.details["field"] == "first_name"

    def test_a_server_error_is_never_a_payer_field(self, service, helloasso, tier, player):
        helloasso.create_checkout_intent.side_effect = PaymentProviderError(
            "HelloAsso answered 500",
            status_code=500,
            provider_errors=[{"code": "ArgumentInvalid", "message": "Le champ nom est invalide"}],
        )

        with pytest.raises(PaymentProviderError):
            service.start_checkout(player.id, IDENTITY, ACCEPTED)


class TestHelloAssoConfiguration:
    def test_built_from_the_settings_once(self, test_app, monkeypatch):
        for key, value in {
            "HELLOASSO_CLIENT_ID": "id",
            "HELLOASSO_CLIENT_SECRET": "secret",
            "HELLOASSO_ORGANIZATION_SLUG": "club",
            "HELLOASSO_API_BASE": "https://ha",
        }.items():
            monkeypatch.setitem(test_app.config, key, value)
        service = MembershipService()

        client = service.helloasso

        assert isinstance(client, HelloAssoClient)
        assert (client.config.organization_slug, client.config.base_url) == ("club", "https://ha")
        assert service.helloasso is client

    def test_nothing_to_sync_without_helloasso(self, test_app, monkeypatch):
        monkeypatch.setitem(test_app.config, "HELLOASSO_CLIENT_ID", None)

        assert MembershipService().sync_pending() == 0


class TestConfirmationWithoutOrder:
    def test_an_intent_without_its_order_leaves_the_membership_pending(
        self, service, helloasso, tier, player
    ):
        service.start_checkout(player.id, IDENTITY, ACCEPTED)
        membership = service.get_overview(player.id).membership
        helloasso.get_checkout_intent.return_value = {
            "id": 9001,
            "metadata": {"membership_id": str(membership.id)},
        }

        assert service.confirm_checkout(9001).status == MEMBERSHIP_STATUS_PENDING
