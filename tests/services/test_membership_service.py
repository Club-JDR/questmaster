"""Tests for MembershipService (eligibility, HelloAsso checkout and its confirmation)."""

from datetime import date, timedelta
from unittest.mock import Mock, patch

import pytest

from config.constants import (
    BADGE_OS_ID,
    INFRACTION_SEVERITY_NOTE,
    INFRACTION_SEVERITY_REMINDER,
    INFRACTION_SEVERITY_WARNING,
    MEMBERSHIP_DONATION_MAX_CENTS,
    MEMBERSHIP_STATUS_ACTIVE,
    MEMBERSHIP_STATUS_PENDING,
    MEMBERSHIP_STATUS_REFUNDED,
    PAYMENT_STATE_PAID,
    PAYMENT_STATE_PENDING,
)
from core.client.helloasso import HelloAssoClient
from core.exceptions import MembershipError, PaymentProviderError, ValidationError
from core.extensions import cache
from core.models import DiscordTask, Membership, MembershipTier
from core.services.discord_outbox import DiscordOutboxService
from core.services.membership import (
    REASON_NO_BADGE,
    REASON_RECENT_INFRACTION,
    TIER_DESCRIPTION_MAX,
    CheckoutChoices,
    MemberIdentity,
    MembershipService,
)
from core.services.setting import SettingsService
from core.services.showcase import KEY_FIGURES_CACHE_KEY
from core.utils.timezone import now_utc
from tests.factories import InfractionFactory, UserFactory, UserTrophyFactory

SEASON = 2099  # never a real season of the dev database
IDENTITY = MemberIdentity(first_name=" Ada ", last_name="Lovelace", email="ada@example.org")
ACCEPTED = CheckoutChoices(accepts_rules=True)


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

        assert helloasso.get_checkout_intent.call_count == 1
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

        assert service.handle_notification(forged).status == MEMBERSHIP_STATUS_PENDING
        helloasso.get_checkout_intent.assert_called_once_with(9001)

    def test_notification_by_metadata(self, db_session, service, helloasso, pending):
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id)
        payload = {"eventType": "Order", "data": {}, "metadata": {"membership_id": pending.id}}

        assert service.handle_notification(payload).status == MEMBERSHIP_STATUS_ACTIVE

    def test_notification_about_nothing(self, db_session, service, helloasso):
        assert service.handle_notification({"eventType": "Form", "data": {}}) is None
        helloasso.get_checkout_intent.assert_not_called()

    def test_return_page_only_for_the_payer(self, db_session, service, pending):
        other = UserFactory(db_session)

        assert service.confirm_own_checkout(other.id, 9001) is None
        assert service.confirm_own_checkout(pending.user_id, 9001) is not None

    def test_sync_confirms_lost_webhooks(self, db_session, service, helloasso, pending):
        helloasso.get_checkout_intent.return_value = _paid_intent(pending.id)

        assert service.sync_pending() == 1
        assert pending.status == MEMBERSHIP_STATUS_ACTIVE


class TestTiers:
    def test_create_tier_enqueues_its_role(self, db_session, service, mock_discord):
        mock_discord.create_role.return_value = {"id": "88"}

        tier = service.create_tier(SEASON, 1500)
        service.outbox.drain()

        assert tier.label == "Adhésion"
        mock_discord.create_role.assert_called_once_with(
            name=f"Adhérent·es {SEASON}", permissions="0"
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
