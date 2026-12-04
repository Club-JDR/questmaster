"""Tests for MembershipService (eligibility, HelloAsso checkout and its confirmation)."""

from datetime import date, datetime, timedelta, timezone
from unittest.mock import Mock, patch

import pytest

from config.constants import (
    BADGE_OS_ID,
    INFRACTION_SEVERITY_NOTE,
    INFRACTION_SEVERITY_REMINDER,
    INFRACTION_SEVERITY_WARNING,
    MEMBERSHIP_DONATION_MAX_CENTS,
    MEMBERSHIP_STATUS_ACTIVE,
    MEMBERSHIP_STATUS_EXPIRED,
    MEMBERSHIP_STATUS_PENDING,
    MEMBERSHIP_STATUS_REFUNDED,
    PAYMENT_METHOD_CHEQUE,
    PAYMENT_STATE_PAID,
    PAYMENT_STATE_PENDING,
    PAYMENT_STATE_REFUNDED,
)
from core.client.helloasso import HelloAssoClient
from core.exceptions import (
    MembershipError,
    NotFoundError,
    PaymentProviderError,
    RateLimitedError,
    ValidationError,
)
from core.extensions import cache
from core.models import DiscordTask, Membership, MembershipTier, Payment
from core.services.discord_outbox import DiscordOutboxService
from core.services.membership import (
    REASON_NO_BADGE,
    REASON_RECENT_INFRACTION,
    TIER_DESCRIPTION_MAX,
    CheckoutChoices,
    ManualMembership,
    MemberIdentity,
    MembershipService,
    payment_method,
)
from core.services.rate_limit import PAYMENT_LIMIT, PAYMENT_WEBHOOK_LIMIT, RateLimitService
from core.services.setting import SettingsService
from core.services.showcase import KEY_FIGURES_CACHE_KEY
from core.utils.timezone import now_utc
from tests.factories import InfractionFactory, UserFactory, UserTrophyFactory

SEASON = 2099  # never a real season of the dev database
IDENTITY = MemberIdentity(first_name=" Ada ", last_name="Lovelace", email="ada@example.org")
ACCEPTED = CheckoutChoices(accepts_rules=True)
ADDRESS = "203.0.113.7"  # the webhook caller (TEST-NET-3)


@pytest.fixture(autouse=True)
def fixed_season():
    """Make the current season one the dev database never holds."""
    with patch("core.services.membership.current_season", return_value=SEASON):
        yield


@pytest.fixture
def helloasso():
    """A HelloAsso client mock: intent 9001 created, then read back unpaid."""
    client = Mock(spec=HelloAssoClient)
    client.create_checkout_intent.return_value = {"id": 9001, "redirectUrl": "https://ha/pay"}
    client.get_checkout_intent.return_value = {"id": 9001, "metadata": {}}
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


def _paid_intent(membership_id: int, state: str = "Authorized") -> dict:
    return {
        "id": 9001,
        "metadata": {"membership_id": str(membership_id)},
        "order": {
            "id": 5005,
            "payer": {"firstName": "Ada", "lastName": "King", "email": "ada@king.org"},
            "payments": [{"id": 1, "state": state, "amount": 1500}],
        },
    }


def _grant_tasks(db_session) -> list[DiscordTask]:
    return (
        db_session.query(DiscordTask)
        .filter(DiscordTask.task_type == "grant_membership_role", DiscordTask.status == "pending")
        .all()
    )


class TestEligibility:
    def test_player_with_badge_may_join(self, db_session, service, player):
        assert service.eligibility_reasons(player.id) == []

    def test_without_badge(self, db_session, service):
        user = UserFactory(db_session)
        UserTrophyFactory(db_session, user_id=user.id, trophy_id=BADGE_OS_ID, quantity=0)

        assert service.eligibility_reasons(user.id) == [REASON_NO_BADGE]

    def test_recent_warning_blocks(self, db_session, service, player):
        InfractionFactory(db_session, user_id=player.id, severity=INFRACTION_SEVERITY_WARNING)

        assert service.eligibility_reasons(player.id) == [REASON_RECENT_INFRACTION]

    def test_old_warning_and_recent_reminder_do_not_block(self, db_session, service, player):
        old = now_utc() - timedelta(days=200)
        InfractionFactory(
            db_session, user_id=player.id, severity=INFRACTION_SEVERITY_WARNING, created_at=old
        )
        InfractionFactory(db_session, user_id=player.id, severity=INFRACTION_SEVERITY_REMINDER)

        assert service.eligibility_reasons(player.id) == []

    def test_severity_and_window_are_settings(self, db_session, service, player):
        InfractionFactory(
            db_session,
            user_id=player.id,
            severity=INFRACTION_SEVERITY_REMINDER,
            created_at=now_utc() - timedelta(days=200),
        )
        SettingsService().update(
            operational={
                "membership_blocking_severity": INFRACTION_SEVERITY_REMINDER,
                "membership_infraction_window_months": 12,
            }
        )

        assert service.eligibility_reasons(player.id) == [REASON_RECENT_INFRACTION]

    def test_note_severity_setting_is_accepted(self, db_session):
        settings = SettingsService()
        settings.update(operational={"membership_blocking_severity": INFRACTION_SEVERITY_NOTE})

        assert settings.get_membership_blocking_severity() == INFRACTION_SEVERITY_NOTE

    def test_unknown_severity_setting_is_refused(self, db_session):
        with pytest.raises(ValidationError):
            SettingsService().update(operational={"membership_blocking_severity": 9})


class TestCurrentOffer:
    def test_earliest_open_season(self, db_session, service, tier):
        db_session.add(MembershipTier(season=SEASON + 1, label="Adhésion", price_cents=1500))
        db_session.flush()
        assert service.current_offer() == tier

    def test_next_season_opened_ahead(self, db_session, service, tier):
        tier.is_active = False
        upcoming = MembershipTier(season=SEASON + 1, label="Adhésion", price_cents=1500)
        db_session.add(upcoming)
        db_session.flush()
        assert service.current_offer() == upcoming

    def test_closed_without_helloasso(self, db_session, tier):
        assert MembershipService(helloasso=None).current_offer() is None


class TestSeasonToJoin:
    @pytest.fixture
    def next_tier(self, db_session):
        """Next season's tier, opened ahead of time."""
        tier = MembershipTier(season=SEASON + 1, label="Adhésion", price_cents=1500)
        db_session.add(tier)
        db_session.flush()
        return tier

    @staticmethod
    def _join(db_session, user, tier):
        db_session.add(
            Membership(
                user_id=user.id,
                tier=tier,
                season=tier.season,
                status=MEMBERSHIP_STATUS_ACTIVE,
                first_name="Ada",
                last_name="Lovelace",
                email="ada@example.org",
            )
        )
        db_session.flush()

    def test_next_season_opens_alone(self, db_session, service, next_tier, player):
        overview = service.get_overview(player.id)

        assert (overview.season, overview.tier) == (SEASON + 1, next_tier)

    def test_this_season_first_while_not_joined(
        self, db_session, service, tier, next_tier, player
    ):
        assert service.get_overview(player.id).season == SEASON

    def test_next_season_once_this_one_joined(self, db_session, service, tier, next_tier, player):
        self._join(db_session, player, tier)

        overview = service.get_overview(player.id)

        assert (overview.season, overview.tier, overview.membership) == (
            SEASON + 1,
            next_tier,
            None,
        )

    def test_this_seasons_membership_without_a_next_one(self, db_session, service, tier, player):
        self._join(db_session, player, tier)

        overview = service.get_overview(player.id)

        assert overview.season == SEASON
        assert overview.membership.status == MEMBERSHIP_STATUS_ACTIVE

    def test_checkout_pays_next_season(self, db_session, service, helloasso, next_tier, player):
        service.start_checkout(player.id, IDENTITY, ACCEPTED)

        request = helloasso.create_checkout_intent.call_args.args[0]
        assert request.item_name == f"Adhésion {SEASON + 1}"
        assert request.metadata["season"] == str(SEASON + 1)

    def test_closed_without_any_open_tier(self, db_session, service, player):
        overview = service.get_overview(player.id)

        assert (overview.season, overview.tier) == (SEASON, None)


class TestCheckout:
    def test_opens_a_checkout(self, db_session, service, helloasso, tier, player):
        url = service.start_checkout(player.id, IDENTITY, ACCEPTED)

        assert url == "https://ha/pay"
        membership = service.get_overview(player.id).membership
        assert membership.status == MEMBERSHIP_STATUS_PENDING
        assert membership.first_name == "Ada"
        assert [(p.checkout_intent_id, p.amount_cents) for p in membership.payments] == [
            (9001, 1500)
        ]
        request = helloasso.create_checkout_intent.call_args.args[0]
        assert request.amount_cents == 1500
        assert request.metadata["membership_id"] == str(membership.id)
        assert request.metadata["discord_id"] == player.id
        assert request.return_url.endswith("/adherer/merci/")

    def test_closed_without_tier(self, db_session, service, player):
        with pytest.raises(MembershipError) as exc:
            service.start_checkout(player.id, IDENTITY, ACCEPTED)
        assert exc.value.code == "MEMBERSHIP_CLOSED"

    def test_closed_without_helloasso_credentials(self, db_session, tier, player):
        with pytest.raises(MembershipError) as exc:
            MembershipService().start_checkout(player.id, IDENTITY, ACCEPTED)
        assert exc.value.code == "MEMBERSHIP_CLOSED"

    def test_not_eligible(self, db_session, service, helloasso, tier):
        user = UserFactory(db_session)

        with pytest.raises(MembershipError) as exc:
            service.start_checkout(user.id, IDENTITY, ACCEPTED)

        assert exc.value.code == "MEMBERSHIP_NOT_ELIGIBLE"
        assert exc.value.details["reasons"] == [REASON_NO_BADGE]
        helloasso.create_checkout_intent.assert_not_called()

    def test_identity_is_required(self, db_session, service, tier, player):
        with pytest.raises(ValidationError):
            service.start_checkout(
                player.id, MemberIdentity("Ada", "Lovelace", "not-an-email"), ACCEPTED
            )

    def test_already_member(self, db_session, service, helloasso, tier, player):
        service.start_checkout(player.id, IDENTITY, ACCEPTED)
        membership = service.get_overview(player.id).membership
        helloasso.get_checkout_intent.return_value = _paid_intent(membership.id)
        service.confirm_checkout(9001)

        with pytest.raises(MembershipError) as exc:
            service.start_checkout(player.id, IDENTITY, ACCEPTED)
        assert exc.value.code == "ALREADY_MEMBER"

    def test_retry_reuses_the_pending_membership(
        self, db_session, service, helloasso, tier, player
    ):
        service.start_checkout(player.id, IDENTITY, ACCEPTED)
        helloasso.create_checkout_intent.return_value = {"id": 9002, "redirectUrl": "https://ha/2"}

        service.start_checkout(
            player.id, MemberIdentity("Ada", "Byron", "ada@example.org"), ACCEPTED
        )

        membership = service.get_overview(player.id).membership
        assert membership.last_name == "Byron"
        assert [p.checkout_intent_id for p in membership.payments] == [9001, 9002]

    def test_rules_must_be_accepted(self, db_session, service, helloasso, tier, player):
        with pytest.raises(ValidationError) as exc:
            service.start_checkout(player.id, IDENTITY)

        assert exc.value.details["field"] == "accepts_rules"
        helloasso.create_checkout_intent.assert_not_called()

    @pytest.mark.parametrize("donation", [-1, MEMBERSHIP_DONATION_MAX_CENTS + 1, "abc"])
    def test_donation_bounds(self, db_session, service, tier, player, donation):
        choices = CheckoutChoices(accepts_rules=True, donation_cents=donation)

        with pytest.raises(ValidationError) as exc:
            service.start_checkout(player.id, IDENTITY, choices)

        assert exc.value.details["field"] == "donation_cents"

    def test_donation_adds_to_the_total(self, db_session, service, helloasso, tier, player):
        choices = CheckoutChoices(accepts_rules=True, donation_cents=500)

        service.start_checkout(player.id, IDENTITY, choices)

        request = helloasso.create_checkout_intent.call_args.args[0]
        assert (request.amount_cents, request.contains_donation) == (2000, True)
        membership = service.get_overview(player.id).membership
        assert membership.rules_accepted_at is not None
        (payment,) = membership.payments
        assert (payment.amount_cents, payment.donation_cents) == (2000, 500)

    def test_no_donation_by_default(self, db_session, service, helloasso, tier, player):
        service.start_checkout(player.id, IDENTITY, ACCEPTED)

        request = helloasso.create_checkout_intent.call_args.args[0]
        assert (request.amount_cents, request.contains_donation) == (1500, False)

    def test_helloasso_failure_stores_nothing(self, db_session, service, helloasso, tier, player):
        helloasso.create_checkout_intent.side_effect = PaymentProviderError("down")

        with pytest.raises(PaymentProviderError):
            service.start_checkout(player.id, IDENTITY, ACCEPTED)
        db_session.rollback()  # what the API's error handling does

        assert service.get_overview(player.id).membership is None

    @pytest.mark.parametrize(
        "message, field",
        [
            ("Le champ prénom est invalide", "first_name"),
            ("Le champ nom est invalide", "last_name"),
            ("Le champ email est invalide", "email"),
        ],
    )
    def test_a_payer_field_helloasso_refuses_is_a_validation_error(
        self, db_session, service, helloasso, tier, player, message, field
    ):
        helloasso.create_checkout_intent.side_effect = PaymentProviderError(
            "HelloAsso answered 400",
            status_code=400,
            provider_errors=[{"code": "ArgumentInvalid", "message": message}],
        )

        with pytest.raises(ValidationError) as exc:
            service.start_checkout(player.id, IDENTITY, ACCEPTED)

        assert exc.value.code == "PAYER_REFUSED"
        assert exc.value.details["field"] == field

    def test_another_refusal_stays_a_provider_error(
        self, db_session, service, helloasso, tier, player
    ):
        helloasso.create_checkout_intent.side_effect = PaymentProviderError(
            "HelloAsso answered 400",
            status_code=400,
            provider_errors=[
                {"code": "ArgumentInvalid", "message": "Le champ BackUrl est invalide"}
            ],
        )

        with pytest.raises(PaymentProviderError):
            service.start_checkout(player.id, IDENTITY, ACCEPTED)

    def test_return_urls_use_the_return_base(
        self, test_app, db_session, service, helloasso, tier, player, monkeypatch
    ):
        monkeypatch.setitem(test_app.config, "HELLOASSO_RETURN_BASE_URL", "https://tunnel.example")

        service.start_checkout(player.id, IDENTITY, ACCEPTED)

        request = helloasso.create_checkout_intent.call_args.args[0]
        assert request.return_url == "https://tunnel.example/adherer/merci/"
        assert request.back_url == "https://tunnel.example/adherer/"


class TestConfirmation:
    @pytest.fixture
    def pending(self, db_session, service, tier, player):
        service.start_checkout(player.id, IDENTITY, ACCEPTED)
        return service.get_overview(player.id).membership

    def test_paid_intent_activates_and_grants_the_role(
        self, db_session, service, helloasso, mock_discord, pending, player
    ):
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id)

        membership = service.confirm_checkout(9001)

        assert membership.status == MEMBERSHIP_STATUS_ACTIVE
        assert membership.expires_on == date(SEASON, 12, 31)
        assert (membership.last_name, membership.email) == ("King", "ada@king.org")
        assert membership.payments[0].state == PAYMENT_STATE_PAID
        assert membership.payments[0].order_id == 5005
        service.outbox.drain()
        mock_discord.add_role_to_user.assert_called_once_with(player.id, "77")

    def test_activation_clears_the_site_figures(self, service, helloasso, pending):
        cache.set(KEY_FIGURES_CACHE_KEY, {"members": 0})
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id)

        service.confirm_checkout(9001)

        assert cache.get(KEY_FIGURES_CACHE_KEY) is None

    def test_paid_membership_is_welcomed(
        self, test_app, db_session, service, helloasso, mock_discord, pending, player, monkeypatch
    ):
        monkeypatch.setitem(test_app.config, "MEMBERS_CHANNEL_ID", "555")
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id)

        service.confirm_checkout(9001)
        service.outbox.drain()

        content, channel = mock_discord.send_message.call_args.args
        assert channel == "555"
        assert f"<@{player.id}>" in content and str(SEASON) in content
        assert mock_discord.send_message.call_args.kwargs["allowed_mentions"] == {
            "parse": [],
            "users": [player.id],
        }

    def test_no_welcome_without_a_members_channel(
        self, test_app, db_session, service, helloasso, mock_discord, pending, monkeypatch
    ):
        monkeypatch.setitem(test_app.config, "MEMBERS_CHANNEL_ID", None)
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id)

        service.confirm_checkout(9001)
        service.outbox.drain()

        mock_discord.send_message.assert_not_called()

    def test_is_idempotent(self, db_session, service, helloasso, pending):
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id)
        service.confirm_checkout(9001)

        service.confirm_checkout(9001)

        assert pending.status == MEMBERSHIP_STATUS_ACTIVE
        assert len(_grant_tasks(db_session)) == 1

    def test_unpaid_intent_stays_pending(self, db_session, service, pending):
        membership = service.confirm_checkout(9001)

        assert membership.status == MEMBERSHIP_STATUS_PENDING
        assert membership.payments[0].state == PAYMENT_STATE_PENDING

    def test_mismatched_metadata_is_ignored(self, db_session, service, helloasso, pending):
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id + 1)

        assert service.confirm_checkout(9001).status == MEMBERSHIP_STATUS_PENDING
        assert _grant_tasks(db_session) == []

    def test_refunded_intent(self, db_session, service, helloasso, pending):
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id, "Refunded")

        assert service.confirm_checkout(9001).status == MEMBERSHIP_STATUS_REFUNDED

    def test_refund_after_payment_takes_the_role_back(
        self, db_session, service, helloasso, mock_discord, pending, player
    ):
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id)
        service.confirm_checkout(9001)
        cache.set(KEY_FIGURES_CACHE_KEY, {"members": 1})
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id, "Refunded")

        membership = service.confirm_checkout(9001)
        service.outbox.drain()

        assert membership.status == MEMBERSHIP_STATUS_REFUNDED
        assert membership.payments[0].state == PAYMENT_STATE_REFUNDED
        mock_discord.remove_role_from_user.assert_called_once_with(player.id, "77")
        assert cache.get(KEY_FIGURES_CACHE_KEY) is None

    def test_refunded_payment_is_not_re_read(self, db_session, service, helloasso, pending):
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id, "Refunded")
        service.confirm_checkout(9001)

        service.confirm_checkout(9001)

        assert helloasso.get_checkout_intent.call_count == 1

    def test_refund_notification_by_metadata(self, db_session, service, helloasso, pending):
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id)
        service.confirm_checkout(9001)
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id, "Refunded")
        payload = {"eventType": "Payment", "data": {}, "metadata": {"membership_id": pending.id}}

        assert service.handle_notification(payload, ADDRESS).status == MEMBERSHIP_STATUS_REFUNDED

    def test_unknown_intent(self, db_session, service, helloasso):
        assert service.confirm_checkout(424242) is None
        helloasso.get_checkout_intent.assert_not_called()

    def test_forged_notification_is_re_read(self, db_session, service, helloasso, pending):
        """A webhook claiming a payment changes nothing unless HelloAsso confirms it."""
        forged = {
            "eventType": "Order",
            "data": {"checkoutIntentId": 9001, "payments": [{"state": "Authorized"}]},
            "metadata": {"membership_id": str(pending.id)},
        }

        assert service.handle_notification(forged, ADDRESS).status == MEMBERSHIP_STATUS_PENDING
        helloasso.get_checkout_intent.assert_called_once_with(9001)

    def test_notification_by_metadata(self, db_session, service, helloasso, pending):
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id)
        payload = {"eventType": "Order", "data": {}, "metadata": {"membership_id": pending.id}}

        assert service.handle_notification(payload, ADDRESS).status == MEMBERSHIP_STATUS_ACTIVE

    def test_notification_about_nothing(self, db_session, service, helloasso):
        assert service.handle_notification({"eventType": "Form", "data": {}}, ADDRESS) is None
        helloasso.get_checkout_intent.assert_not_called()

    def test_return_page_only_for_the_payer(self, db_session, service, pending):
        other = UserFactory(db_session)

        assert service.confirm_own_checkout(other.id, 9001) is None
        assert service.confirm_own_checkout(pending.user_id, 9001) is not None

    def test_sync_confirms_lost_webhooks(self, db_session, service, helloasso, pending):
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id)

        assert service.sync_pending() == 1
        assert pending.status == MEMBERSHIP_STATUS_ACTIVE


class TestRateLimits:
    """Each of these calls HelloAsso: a member or an address may not loop on them."""

    @pytest.fixture
    def limits(self, test_app, monkeypatch):
        monkeypatch.setitem(test_app.config, "RATE_LIMITS_ENABLED", True)
        limits = RateLimitService()
        limits.reset()
        yield limits
        limits.reset()

    def test_checkout_past_the_limit_never_reaches_helloasso(
        self, db_session, service, helloasso, tier, player, limits
    ):
        for _ in range(PAYMENT_LIMIT.count):
            limits.hit(PAYMENT_LIMIT, player.id)

        with pytest.raises(RateLimitedError):
            service.start_checkout(player.id, IDENTITY, ACCEPTED)
        helloasso.create_checkout_intent.assert_not_called()

    def test_a_refused_checkout_does_not_count(
        self, db_session, service, helloasso, tier, player, limits
    ):
        for _ in range(PAYMENT_LIMIT.count + 1):
            with pytest.raises(ValidationError):
                service.start_checkout(player.id, IDENTITY, CheckoutChoices())

        service.start_checkout(player.id, IDENTITY, ACCEPTED)

    def test_return_page_shares_the_checkout_limit(
        self, db_session, service, helloasso, tier, player, limits
    ):
        service.start_checkout(player.id, IDENTITY, ACCEPTED)
        for _ in range(PAYMENT_LIMIT.count - 1):
            service.confirm_own_checkout(player.id, 9001)
        helloasso.get_checkout_intent.reset_mock()

        with pytest.raises(RateLimitedError):
            service.confirm_own_checkout(player.id, 9001)
        helloasso.get_checkout_intent.assert_not_called()

    def test_webhook_is_limited_per_address(self, db_session, service, helloasso, limits):
        for _ in range(PAYMENT_WEBHOOK_LIMIT.count):
            limits.hit_from_address(PAYMENT_WEBHOOK_LIMIT, ADDRESS)
        payload = {"data": {"checkoutIntentId": 9001}}

        with pytest.raises(RateLimitedError):
            service.handle_notification(payload, ADDRESS)
        assert service.handle_notification(payload, "198.51.100.1") is None
        helloasso.get_checkout_intent.assert_not_called()  # 9001 is no payment of ours


class TestTiers:
    def test_create_tier_enqueues_its_role(self, db_session, service, mock_discord):
        mock_discord.create_role.return_value = {"id": "88"}

        tier = service.create_tier(SEASON, 1500)
        service.outbox.drain()

        assert tier.label == "Adhésion"
        mock_discord.create_role.assert_called_once_with(
            name=f"Adhérent·es {SEASON}", permissions="0", exact_name=True
        )
        assert db_session.get(MembershipTier, tier.id).discord_role_id == "88"

    def test_duplicate_tier(self, db_session, service, tier):
        with pytest.raises(ValidationError):
            service.create_tier(SEASON, 2000, "Adhésion")

    def test_role_grant_waits_for_the_role(
        self, db_session, service, helloasso, mock_discord, tier, player
    ):
        tier.discord_role_id = None
        service.start_checkout(player.id, IDENTITY, ACCEPTED)
        membership = service.get_overview(player.id).membership
        helloasso.get_checkout_intent.return_value = _paid_intent(membership.id)
        service.confirm_checkout(9001)

        service.outbox.drain()

        mock_discord.add_role_to_user.assert_not_called()
        (task,) = [
            task
            for task in db_session.query(DiscordTask).filter_by(task_type="grant_membership_role")
            if task.payload.get("membership_id") == membership.id
        ]
        assert task.status == "pending"
        assert "no Discord role yet" in task.last_error

    def test_update_tier(self, db_session, service, tier):
        updated = service.update_tier(tier.id, {"price_cents": 2000, "is_active": False})

        assert (updated.price_cents, updated.is_active) == (2000, False)
        assert service.get_overview("1").tier is None

    def test_tier_description(self, db_session, service, tier):
        assert service.update_tier(tier.id, {"description": " - Vote "}).description == "- Vote"
        assert service.update_tier(tier.id, {"description": ""}).description is None
        with pytest.raises(ValidationError):
            service.update_tier(tier.id, {"description": "x" * (TIER_DESCRIPTION_MAX + 1)})

    def test_tier_site_text(self, db_session, service, tier):
        assert service.update_tier(tier.id, {"site_text": " {saison} "}).site_text == "{saison}"
        assert service.update_tier(tier.id, {"site_text": ""}).site_text is None
        with pytest.raises(ValidationError) as exc:
            service.update_tier(tier.id, {"site_text": "x" * (TIER_DESCRIPTION_MAX + 1)})
        assert exc.value.details["field"] == "site_text"

    def test_site_text_fills_season_and_price(self, db_session, service, tier):
        tier.price_cents = 1550
        tier.site_text = "{saison}, {prix}, {autre}"
        assert service.site_text(tier) == f"{tier.season}, 15,50\N{NO-BREAK SPACE}€, {{autre}}"

    def test_site_text_default(self, db_session, service, tier):
        tier.site_text = None
        text = service.site_text(tier)
        assert f"Les adhésions {tier.season} sont ouvertes" in text
        assert "{" not in text

    def test_tier_changes_purge_the_site_pages(self, db_session, service, tier):
        with patch("core.services.membership.ShowcaseService.purge_site_pages") as purge:
            service.update_tier(tier.id, {"is_active": False})
            service.create_tier(SEASON + 1, 1500)
        assert purge.call_count == 2

    def test_tier_rules_url(self, db_session, service, tier):
        link = "https://discord.com/channels/1/2/3"
        assert service.update_tier(tier.id, {"rules_url": f" {link} "}).rules_url == link
        assert service.update_tier(tier.id, {"rules_url": ""}).rules_url is None

    @pytest.mark.parametrize(
        "url", ["http://discord.com/channels/1/2/3", "javascript:alert(1)", "/regles/", "https://"]
    )
    def test_tier_rules_url_https_only(self, db_session, service, tier, url):
        with pytest.raises(ValidationError) as exc:
            service.update_tier(tier.id, {"rules_url": url})
        assert exc.value.details["field"] == "rules_url"


def _membership(db_session, tier, user, **values) -> Membership:
    membership = Membership(
        user_id=user.id,
        tier_id=tier.id,
        season=tier.season,
        first_name="Ada",
        last_name="Lovelace",
        email="ada@example.org",
        **values,
    )
    db_session.add(membership)
    db_session.flush()
    return membership


def _on(day: date):
    """Make the service's clock read noon of a day."""
    noon = datetime(day.year, day.month, day.day, 12, tzinfo=timezone.utc)
    return patch("core.services.membership.now_utc", return_value=noon)


class TestSeasonEnd:
    @pytest.fixture
    def active(self, db_session, tier, player):
        return _membership(
            db_session,
            tier,
            player,
            status=MEMBERSHIP_STATUS_ACTIVE,
            expires_on=date(SEASON, 12, 31),
        )

    def test_role_kept_through_january(self, db_session, service, mock_discord, active):
        with _on(date(SEASON + 1, 1, 31)):
            service.expire_ended()

        assert active.status == MEMBERSHIP_STATUS_ACTIVE

    def test_expires_in_february_and_loses_the_role(
        self, db_session, service, mock_discord, active, player
    ):
        with _on(date(SEASON + 1, 2, 1)):
            assert service.expire_ended() >= 1
        service.outbox.drain()

        assert active.status == MEMBERSHIP_STATUS_EXPIRED
        mock_discord.remove_role_from_user.assert_any_call(player.id, "77")

    def test_member_gone_from_the_server(self, db_session, service, mock_discord, active):
        from core.exceptions import DiscordAPIError

        mock_discord.remove_role_from_user.side_effect = DiscordAPIError("Unknown Member", 404)
        with _on(date(SEASON + 1, 2, 1)):
            service.expire_ended()
        service.outbox.drain()

        task = (
            db_session.query(DiscordTask)
            .filter_by(task_type="revoke_membership_role")
            .filter(DiscordTask.payload["membership_id"].as_integer() == active.id)
            .one()
        )
        assert task.status == "done"


class TestIdentityErasure:
    def test_erased_three_years_after_the_season(self, db_session, service, player):
        old_tier = MembershipTier(season=SEASON - 4, label="Adhésion", price_cents=1500)
        kept_tier = MembershipTier(season=SEASON - 3, label="Adhésion", price_cents=1500)
        db_session.add_all([old_tier, kept_tier])
        db_session.flush()
        old = _membership(db_session, old_tier, player, status=MEMBERSHIP_STATUS_EXPIRED)
        old.payments.append(
            Payment(
                provider="helloasso",
                amount_cents=1500,
                state=PAYMENT_STATE_PAID,
                raw_payload={"order": {"payer": {"email": "ada@example.org"}}},
            )
        )
        kept = _membership(db_session, kept_tier, player, status=MEMBERSHIP_STATUS_EXPIRED)

        assert service.erase_old_identities() >= 1

        assert (old.first_name, old.last_name, old.email, old.user_id) == ("", "", "", None)
        assert old.payments[0].raw_payload is None
        assert (old.payments[0].amount_cents, old.season) == (1500, SEASON - 4)
        assert (kept.email, kept.user_id) == ("ada@example.org", player.id)

    def test_done_once(self, db_session, service, player):
        old_tier = MembershipTier(season=SEASON - 5, label="Adhésion", price_cents=1500)
        db_session.add(old_tier)
        db_session.flush()
        _membership(db_session, old_tier, player, status=MEMBERSHIP_STATUS_EXPIRED)
        service.erase_old_identities()

        assert service.erase_old_identities() == 0


class TestSeasonAnnouncement:
    @pytest.fixture
    def channel(self, test_app, monkeypatch):
        monkeypatch.setitem(test_app.config, "MEMBERS_CHANNEL_ID", "555")

    def _announcements(self, db_session) -> list[DiscordTask]:
        return (
            db_session.query(DiscordTask)
            .filter_by(task_type="announce_membership_season", status="pending")
            .all()
        )

    def test_first_tier_reminds_last_seasons_members(
        self, db_session, service, mock_discord, channel
    ):
        db_session.add(
            MembershipTier(season=SEASON, label="Adhésion", price_cents=1500, discord_role_id="77")
        )
        db_session.flush()
        mock_discord.create_role.return_value = {"id": "88"}

        service.create_tier(SEASON + 1, 1500)
        service.outbox.drain()

        content, channel_id = mock_discord.send_message.call_args.args
        assert channel_id == "555"
        assert content.startswith(f"<@&77>, votre adhésion {SEASON} se termine")
        assert f"Les adhésions {SEASON + 1} sont ouvertes" in content
        assert "/adherer/" in content
        assert mock_discord.send_message.call_args.kwargs["allowed_mentions"] == {
            "parse": [],
            "roles": ["77"],
        }

    def test_without_a_previous_season(self, db_session, service, mock_discord, channel):
        mock_discord.create_role.return_value = {"id": "88"}

        service.create_tier(SEASON + 1, 1500)
        service.outbox.drain()

        content, _channel = mock_discord.send_message.call_args.args
        assert content.startswith(f"Les adhésions {SEASON + 1} sont ouvertes")
        assert mock_discord.send_message.call_args.kwargs["allowed_mentions"]["roles"] == []

    def test_only_the_seasons_first_tier(self, db_session, service, tier):
        service.create_tier(SEASON, 3000, "Soutien")

        assert not any(
            db_session.get(MembershipTier, task.payload["tier_id"]).season == SEASON
            for task in self._announcements(db_session)
        )

    def test_closed_before_the_post(self, db_session, service, mock_discord, channel):
        tier = service.create_tier(SEASON + 1, 1500)
        service.update_tier(tier.id, {"is_active": False})
        service.outbox.drain()

        mock_discord.send_message.assert_not_called()


def _manual(**values) -> ManualMembership:
    return ManualMembership(
        **{
            "season": SEASON,
            "identity": IDENTITY,
            "amount_cents": 2000,
            "method": PAYMENT_METHOD_CHEQUE,
            "donation_cents": 500,
            **values,
        }
    )


class TestManualEntries:
    def test_adds_an_active_member_with_the_role(
        self, db_session, service, mock_discord, tier, player
    ):
        membership = service.add_member(_manual(user_id=player.id), "1")
        service.outbox.drain()

        assert membership.status == MEMBERSHIP_STATUS_ACTIVE
        assert (membership.first_name, membership.expires_on) == ("Ada", date(SEASON, 12, 31))
        (payment,) = membership.payments
        assert (payment.provider, payment.method, payment.state) == (
            "manual",
            PAYMENT_METHOD_CHEQUE,
            PAYMENT_STATE_PAID,
        )
        assert payment_method(membership) == PAYMENT_METHOD_CHEQUE
        mock_discord.add_role_to_user.assert_called_once_with(player.id, "77")

    def test_without_a_discord_account(self, db_session, service, mock_discord, tier):
        membership = service.add_member(_manual(), "1")
        service.outbox.drain()

        assert membership.user_id is None
        mock_discord.add_role_to_user.assert_not_called()

    def test_a_closed_season_is_fine(self, db_session, service, tier):
        tier.is_active = False

        assert service.add_member(_manual(), "1").tier_id == tier.id

    @pytest.mark.parametrize(
        ("values", "field"),
        [
            ({"season": SEASON + 1}, "season"),
            ({"method": "bitcoin"}, "method"),
            ({"amount_cents": -1}, "amount_cents"),
            ({"donation_cents": 3000}, "donation_cents"),
            ({"user_id": "404"}, "user_id"),
        ],
    )
    def test_refusals(self, db_session, service, tier, values, field):
        with pytest.raises(ValidationError) as exc:
            service.add_member(_manual(**values), "1")
        assert exc.value.details["field"] == field

    def test_one_membership_per_season(self, db_session, service, tier, player):
        service.add_member(_manual(user_id=player.id), "1")

        with pytest.raises(ValidationError) as exc:
            service.add_member(_manual(user_id=player.id), "1")
        assert exc.value.details["field"] == "user_id"


class TestAdminUpdate:
    @pytest.fixture
    def active(self, db_session, service, tier, player):
        membership = service.add_member(_manual(user_id=player.id), "1")
        service.outbox.drain()
        return membership

    def test_corrects_the_email(self, db_session, service, active):
        updated = service.update_member(active.id, {"email": " ada@new.org "}, "1")

        assert (updated.email, updated.first_name) == ("ada@new.org", "Ada")

    @pytest.mark.parametrize(
        "email", ["nope", "ada@org", "ada@.org", "ada@new.", "ada@new..org", "a b@new.org"]
    )
    def test_invalid_email(self, db_session, service, active, email):
        with pytest.raises(ValidationError) as exc:
            service.update_member(active.id, {"email": email}, "1")
        assert exc.value.details["field"] == "email"

    def test_email_with_subdomains(self, db_session, service, active):
        updated = service.update_member(active.id, {"email": "ada.king@mail.new.org"}, "1")

        assert updated.email == "ada.king@mail.new.org"

    def test_cancelling_takes_the_role_back(
        self, db_session, service, mock_discord, active, player
    ):
        service.update_member(active.id, {"status": "cancelled"}, "1")
        service.outbox.drain()

        mock_discord.remove_role_from_user.assert_called_once_with(player.id, "77")

    def test_reactivating_gives_it_again(self, db_session, service, mock_discord, active, player):
        service.update_member(active.id, {"status": "cancelled"}, "1")
        service.update_member(active.id, {"status": "active"}, "1")
        service.outbox.drain()

        assert active.status == MEMBERSHIP_STATUS_ACTIVE
        assert mock_discord.add_role_to_user.call_count == 2

    def test_pending_is_not_an_admin_status(self, db_session, service, active):
        with pytest.raises(ValidationError) as exc:
            service.update_member(active.id, {"status": "pending"}, "1")
        assert exc.value.details["field"] == "status"

    def test_unknown_membership(self, db_session, service):
        with pytest.raises(NotFoundError):
            service.update_member(424242, {"email": "a@b.cd"}, "1")
