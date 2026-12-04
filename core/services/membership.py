"""Membership service: who may join, the HelloAsso checkout, its verified confirmation.

A season is a calendar year. A member joins from QuestMaster, logged in with
Discord: the checkout intent carries their membership id in its ``metadata``, and
nothing HelloAsso sends is trusted as such. The webhook, the return page and the
hourly sync all re-read the intent through the API (``confirm_checkout``), which
is idempotent on the checkout intent id. A season's members keep their role a
grace month after it ends; their identity is erased three years after it ends.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from urllib.parse import urlparse

from dateutil.relativedelta import relativedelta
from flask import current_app

from config.constants import (
    BADGE_CAMPAIGN_GM_ID,
    BADGE_CAMPAIGN_ID,
    BADGE_OS_GM_ID,
    BADGE_OS_ID,
    MEMBERSHIP_ADMIN_STATUSES,
    MEMBERSHIP_DEFAULT_TIER_LABEL,
    MEMBERSHIP_DONATION_MAX_CENTS,
    MEMBERSHIP_GRACE_DAYS,
    MEMBERSHIP_IDENTITY_RETENTION_YEARS,
    MEMBERSHIP_STATUS_ACTIVE,
    MEMBERSHIP_STATUS_EXPIRED,
    MEMBERSHIP_STATUS_PENDING,
    MEMBERSHIP_STATUS_REFUNDED,
    PAYMENT_MANUAL_METHODS,
    PAYMENT_PROVIDER_HELLOASSO,
    PAYMENT_PROVIDER_MANUAL,
    PAYMENT_STATE_PAID,
    PAYMENT_STATE_PENDING,
    PAYMENT_STATE_REFUNDED,
)
from core.client.helloasso import CheckoutRequest, HelloAssoClient, HelloAssoConfig
from core.exceptions import (
    MembershipError,
    NotFoundError,
    PaymentProviderError,
    ValidationError,
)
from core.extensions import cache, db
from core.models import Membership, MembershipTier, Payment
from core.repositories.membership import MembershipRepository, MembershipTierRepository
from core.repositories.user import UserRepository
from core.services.discord_outbox import DiscordOutboxService
from core.services.rate_limit import PAYMENT_LIMIT, PAYMENT_WEBHOOK_LIMIT, RateLimitService
from core.services.setting import SettingsService
from core.services.showcase import KEY_FIGURES_CACHE_KEY, ShowcaseService
from core.utils.logger import sanitize_log_value
from core.utils.timezone import now_utc, to_local

logger = logging.getLogger(__name__)

#: Any game badge shows the person already played on the server.
MEMBERSHIP_BADGE_IDS = (BADGE_OS_ID, BADGE_OS_GM_ID, BADGE_CAMPAIGN_ID, BADGE_CAMPAIGN_GM_ID)
#: Eligibility refusals (``MembershipError.details["reasons"]``).
REASON_NO_BADGE = "NO_BADGE"
REASON_RECENT_INFRACTION = "RECENT_INFRACTION"
#: HelloAsso payment states that mean the money was taken / given back.
_PAID_STATES = frozenset({"Authorized"})
_REFUNDED_STATES = frozenset({"Refunded", "Refunding"})
#: How far back the sync job re-reads checkouts left unconfirmed.
SYNC_WINDOW = timedelta(days=7)
#: Dot-separated domain labels: each character matches one way only, so no backtracking.
_EMAIL = re.compile(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+")
_NAME_MAX = 128
TIER_DESCRIPTION_MAX = 5000
#: The public site's home page « Adhérez » text until a tier has its own:
#: Markdown, ``{saison}`` and ``{prix}`` replaced on display (``site_text``).
TIER_SITE_TEXT_DEFAULT = (
    "Adhérer, c’est aussi faire vivre l’association et contribuer à cette belle aventure "
    "collective ! Votre adhésion vous donne le droit de vote à l’assemblée générale et nous "
    "aide à faire tourner le club au quotidien, à prendre soin de nos outils en ligne et à "
    "organiser des événements pour nous retrouver autour de notre passion commune.\n\n"
    "Les adhésions {saison} sont ouvertes : **{prix}**, valable jusqu'au 31 décembre {saison}. "
    "L'adhésion se fait en ligne sur QuestMaster, avec votre compte Discord, et s'adresse aux "
    "membres qui ont déjà joué sur notre serveur.\n\n"
    "Nous travaillons en partenariat avec "
    "[HelloAsso](https://www.helloasso.com/associations/club-jdr), la plateforme de paiement "
    "des associations, qui gère le paiement des cotisations et le versement des dons."
)
TIER_RULES_URL_MAX = 500
_EMAIL_MAX = 254


@dataclass(frozen=True)
class MemberIdentity:
    """The payer's identity, required to join.

    Attributes:
        first_name: First name.
        last_name: Last name.
        email: Email address.
    """

    first_name: str
    last_name: str
    email: str


@dataclass(frozen=True)
class ManualMembership:
    """A membership an admin records by hand, paid outside HelloAsso.

    Attributes:
        season: Calendar year (a season with a tier, open or closed).
        identity: The member's identity.
        amount_cents: What was paid, the donation included (0 for a free membership).
        method: One of ``PAYMENT_MANUAL_METHODS``.
        donation_cents: The part of it given as a donation.
        user_id: The member's Discord id, to grant the season's role; None without one.
    """

    season: int
    identity: MemberIdentity
    amount_cents: int
    method: str
    donation_cents: int = 0
    user_id: str | None = None


def payment_method(membership: Membership) -> str | None:
    """How a membership was paid: its last paid payment's method, or ``helloasso``.

    Args:
        membership: The membership, its payments loaded.

    Returns:
        ``helloasso``, a ``PAYMENT_MANUAL_METHODS`` value, or None while unpaid.
    """
    paid = [p for p in membership.payments if p.state == PAYMENT_STATE_PAID]
    if not paid:
        return None
    return paid[-1].method or paid[-1].provider


@dataclass(frozen=True)
class MembershipExportRow:
    """A membership as the CSV export lists it.

    Attributes:
        last_name: Payer's last name.
        first_name: Payer's first name.
        email: Payer's email address.
        discord_name: The member's QuestMaster name (empty once their account is gone).
        discord_id: Their Discord id (empty likewise).
        season: Calendar year.
        status: One of ``MEMBERSHIP_STATUSES``.
        activated_at: When the payment was confirmed, or None.
        method: How it was paid (``payment_method``), or None.
        paid_cents: Total of the paid payments, donations included.
        donation_cents: The donations' part of it.
    """

    last_name: str
    first_name: str
    email: str
    discord_name: str
    discord_id: str
    season: int
    status: str
    activated_at: datetime | None
    method: str | None
    paid_cents: int
    donation_cents: int

    @classmethod
    def of(cls, membership: Membership) -> MembershipExportRow:
        """Build the row of a membership (its user and payments loaded)."""
        paid = [p for p in membership.payments if p.state == PAYMENT_STATE_PAID]
        return cls(
            last_name=membership.last_name,
            first_name=membership.first_name,
            email=membership.email,
            discord_name=membership.user.name if membership.user else "",
            discord_id=membership.user_id or "",
            season=membership.season,
            status=membership.status,
            activated_at=membership.activated_at,
            method=payment_method(membership),
            paid_cents=sum(p.amount_cents for p in paid),
            donation_cents=sum(p.donation_cents for p in paid),
        )


@dataclass(frozen=True)
class CheckoutChoices:
    """What the member chose before paying, besides their identity.

    Attributes:
        accepts_rules: Whether they accepted the internal rules (required).
        donation_cents: An optional donation to the club on top of the price, in cents.
    """

    accepts_rules: bool = False
    donation_cents: int = 0


@dataclass(frozen=True)
class MembershipOverview:
    """A member's view of the season they may join.

    Attributes:
        season: That season's calendar year.
        tier: The tier open to joining, or None when joining is closed.
        membership: The member's membership of the season, if any.
        reasons: Why the member may not join (empty when they may).
    """

    season: int
    tier: MembershipTier | None
    membership: Membership | None
    reasons: list[str] = field(default_factory=list)


def current_season() -> int:
    """Return the current season: the calendar year, in the club's timezone."""
    return to_local(now_utc()).year


def _clean_identity(identity: MemberIdentity) -> MemberIdentity:
    """Trim and check the payer's identity.

    Raises:
        ValidationError: If a field is empty, too long, or the email malformed.
    """
    cleaned = MemberIdentity(
        first_name=(identity.first_name or "").strip(),
        last_name=(identity.last_name or "").strip(),
        email=(identity.email or "").strip(),
    )
    for name in ("first_name", "last_name"):
        value = getattr(cleaned, name)
        if not value or len(value) > _NAME_MAX:
            raise ValidationError(f"{name} is required (at most {_NAME_MAX}).", field=name)
    if len(cleaned.email) > _EMAIL_MAX or not _EMAIL.fullmatch(cleaned.email):
        raise ValidationError("A valid email address is required.", field="email")
    return cleaned


def _check_manual_payment(entry: ManualMembership) -> None:
    """Check a manual entry's method, amount and donation.

    Raises:
        ValidationError: If the method is unknown or an amount out of bounds.
    """
    if entry.method not in PAYMENT_MANUAL_METHODS:
        raise ValidationError("Unknown payment method.", field="method")
    if not 0 <= int(entry.amount_cents) <= MEMBERSHIP_DONATION_MAX_CENTS:
        raise ValidationError("Amount out of bounds.", field="amount_cents")
    if not 0 <= int(entry.donation_cents) <= int(entry.amount_cents):
        raise ValidationError("The donation is part of the amount paid.", field="donation_cents")


def _clean_choices(choices: CheckoutChoices) -> CheckoutChoices:
    """Check the accepted rules and the donation.

    Raises:
        ValidationError: If the rules are not accepted or the donation is out of bounds.
    """
    if choices.accepts_rules is not True:
        raise ValidationError("The internal rules must be accepted.", field="accepts_rules")
    try:
        donation = int(choices.donation_cents or 0)
    except TypeError, ValueError:
        donation = -1
    if not 0 <= donation <= MEMBERSHIP_DONATION_MAX_CENTS:
        raise ValidationError(
            f"Donation must be between 0 and {MEMBERSHIP_DONATION_MAX_CENTS} cents.",
            field="donation_cents",
        )
    return CheckoutChoices(accepts_rules=True, donation_cents=donation)


#: Words of HelloAsso's "Le champ <x> est invalide" naming a payer field, most specific
#: first ("prénom" contains "nom").
_PAYER_FIELD_WORDS = (("prénom", "first_name"), ("nom", "last_name"), ("mail", "email"))


def _refused_payer_field(exc: PaymentProviderError) -> str | None:
    """The payer field HelloAsso refused, or None for any other failure.

    HelloAsso checks names against its own rules (no "Test", no repeated
    letters...) and answers 400 ``ArgumentInvalid``, naming the field in French
    only: the member can fix it, unlike a refused URL or amount.
    """
    if exc.status_code != 400:
        return None
    for error in exc.provider_errors:
        if error.get("code") != "ArgumentInvalid":
            continue
        message = str(error.get("message") or "").lower()
        for word, field_name in _PAYER_FIELD_WORDS:
            if word in message:
                return field_name
    return None


def _clean_tier_text(value: str | None, field_name: str) -> str | None:
    """Trim a tier's Markdown text, None when empty.

    Args:
        value: The text sent, or None.
        field_name: ``description`` or ``site_text``, named in the error.

    Returns:
        The trimmed text, or None.

    Raises:
        ValidationError: If it is longer than ``TIER_DESCRIPTION_MAX``.
    """
    text = (value or "").strip()
    if len(text) > TIER_DESCRIPTION_MAX:
        raise ValidationError(
            f"Text is at most {TIER_DESCRIPTION_MAX} characters.", field=field_name
        )
    return text or None


def _format_price(cents: int) -> str:
    """Format a price in euros the French way (``15,50 €``)."""
    return f"{cents // 100},{cents % 100:02d}\N{NO-BREAK SPACE}€"


def _clean_rules_url(value: str | None) -> str | None:
    """Validate a tier's rules link: an absolute https URL, or nothing.

    Args:
        value: The raw link; empty clears it.

    Returns:
        The link to store, or None.

    Raises:
        ValidationError: If set but not an absolute https URL, or too long.
    """
    cleaned = (value or "").strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.netloc or len(cleaned) > TIER_RULES_URL_MAX:
        raise ValidationError("The rules link must be an absolute https URL.", field="rules_url")
    return cleaned


class MembershipService:
    """Joining, payment confirmation and season tiers."""

    def __init__(
        self,
        repository: MembershipRepository | None = None,
        tier_repository: MembershipTierRepository | None = None,
        helloasso: HelloAssoClient | None = None,
        outbox: DiscordOutboxService | None = None,
    ):
        self.repo = repository or MembershipRepository()
        self.tier_repo = tier_repository or MembershipTierRepository()
        self._helloasso = helloasso
        self.outbox = outbox or DiscordOutboxService()
        self.rate_limits = RateLimitService()

    @property
    def helloasso(self) -> HelloAssoClient | None:
        """The HelloAsso client, or None while its credentials are not set."""
        if self._helloasso is None:
            config = current_app.config
            keys = (
                "HELLOASSO_CLIENT_ID",
                "HELLOASSO_CLIENT_SECRET",
                "HELLOASSO_ORGANIZATION_SLUG",
            )
            if not all(config.get(key) for key in keys):
                return None
            self._helloasso = HelloAssoClient(
                HelloAssoConfig(*(config[key] for key in keys), config["HELLOASSO_API_BASE"]),
                cache,
            )
        return self._helloasso

    # -- Eligibility ------------------------------------------------------------

    def eligibility_reasons(self, user_id: str) -> list[str]:
        """Say why a member may not join (the payment aside).

        They need a game badge (they played on the server) and no infraction at
        least as severe as the configured one within the configured window.

        Args:
            user_id: Discord id.

        Returns:
            ``REASON_*`` codes; empty when they may join.
        """
        reasons = []
        if not self.repo.has_badge(user_id, MEMBERSHIP_BADGE_IDS):
            reasons.append(REASON_NO_BADGE)
        settings = SettingsService()
        since = now_utc() - relativedelta(
            months=settings.get_membership_infraction_window_months()
        )
        severity = settings.get_membership_blocking_severity()
        if self.repo.has_infraction_since(user_id, severity, since):
            reasons.append(REASON_RECENT_INFRACTION)
        return reasons

    def get_overview(self, user_id: str) -> MembershipOverview:
        """Return a member's view of the season they may join.

        Joining next season opens as soon as it has an active tier (December for
        the coming year): the member is offered the earliest open season, this
        year's or next, they have not joined yet.

        Args:
            user_id: Discord id.

        Returns:
            The season, its open tier, their membership and what bars them.
        """
        season, tier, membership = self._season_to_join(user_id)
        return MembershipOverview(
            season=season,
            tier=tier,
            membership=membership,
            reasons=self.eligibility_reasons(user_id),
        )

    def _season_to_join(
        self, user_id: str
    ) -> tuple[int, MembershipTier | None, Membership | None]:
        """Pick the season shown on ``/adherer/``: its year, open tier and the member's membership.

        The earliest open season the member is not an active member of; else the
        latest open one they joined; with no open season (or no HelloAsso), this year.
        """
        this_year = current_season()
        shown = (this_year, None, self.repo.find_for_user(user_id, this_year))
        if not self.helloasso:
            return shown
        for season in (this_year, this_year + 1):
            tier = self.tier_repo.find_active(season)
            if tier is None:
                continue
            membership = self.repo.find_for_user(user_id, season)
            shown = (season, tier, membership)
            if membership is None or membership.status != MEMBERSHIP_STATUS_ACTIVE:
                return shown
        return shown

    # -- Checkout ---------------------------------------------------------------

    def _membership_to_pay(
        self, user_id: str, tier: MembershipTier, identity: MemberIdentity
    ) -> Membership:
        """Return the season's membership the checkout pays for, new or reused (flushed).

        Raises:
            MembershipError: If the member already joined this season.
        """
        membership = self.repo.find_for_user(user_id, tier.season)
        if membership is not None and membership.status == MEMBERSHIP_STATUS_ACTIVE:
            raise MembershipError("Already a member this season.", code="ALREADY_MEMBER")
        if membership is None:
            membership = Membership(user_id=user_id, season=tier.season)
            db.session.add(membership)
        membership.tier = tier
        membership.status = MEMBERSHIP_STATUS_PENDING
        membership.first_name = identity.first_name
        membership.last_name = identity.last_name
        membership.email = identity.email
        db.session.flush()
        return membership

    def start_checkout(
        self, user_id: str, identity: MemberIdentity, choices: CheckoutChoices | None = None
    ) -> str:
        """Open a HelloAsso checkout for the season the member may join.

        Args:
            user_id: Discord id of the logged-in member.
            identity: Payer's first name, last name and email.
            choices: The accepted rules and the optional donation.

        Returns:
            HelloAsso's payment page URL.

        Raises:
            ValidationError: If the identity is incomplete, the rules not accepted,
                the donation out of bounds, or HelloAsso refused a payer field (code
                ``PAYER_REFUSED``, ``details["field"]``).
            MembershipError: If joining is closed, the member already joined or may
                not join (``details["reasons"]``).
            PaymentProviderError: If HelloAsso refuses or cannot be reached.
            RateLimitedError: If the member opened too many checkouts lately.
        """
        identity = _clean_identity(identity)
        choices = _clean_choices(choices or CheckoutChoices())
        tier = self._tier_to_join(user_id)
        self.rate_limits.hit(PAYMENT_LIMIT, user_id)
        membership = self._membership_to_pay(user_id, tier, identity)
        membership.rules_accepted_at = now_utc()
        intent = self._create_intent(membership, choices.donation_cents)
        self.repo.add_payment(
            Payment(
                membership=membership,
                provider=PAYMENT_PROVIDER_HELLOASSO,
                checkout_intent_id=int(intent["id"]),
                amount_cents=tier.price_cents + choices.donation_cents,
                donation_cents=choices.donation_cents,
            )
        )
        db.session.commit()
        logger.info(
            f"Checkout {intent['id']} opened for membership {membership.id} "
            f"(user {sanitize_log_value(user_id)}, donation {choices.donation_cents})"
        )
        return intent["redirectUrl"]

    def _tier_to_join(self, user_id: str) -> MembershipTier:
        """Return the open tier the member may join now.

        Raises:
            MembershipError: If joining is closed or the member may not join.
        """
        overview = self.get_overview(user_id)
        if overview.tier is None:
            raise MembershipError("Joining is closed.", code="MEMBERSHIP_CLOSED")
        if overview.reasons:
            raise MembershipError(
                "Not eligible to join.",
                code="MEMBERSHIP_NOT_ELIGIBLE",
                details={"reasons": overview.reasons},
            )
        return overview.tier

    def _create_intent(self, membership: Membership, donation_cents: int) -> dict:
        """Create the HelloAsso checkout intent of a membership.

        Raises:
            ValidationError: If HelloAsso refused a payer field (``PAYER_REFUSED``).
            PaymentProviderError: If HelloAsso refuses anything else or cannot be reached.
        """
        try:
            return self.helloasso.create_checkout_intent(
                self._checkout_request(membership, donation_cents)
            )
        except PaymentProviderError as exc:
            field_name = _refused_payer_field(exc)
            if field_name is None:
                raise
            raise ValidationError(
                "HelloAsso refused the payer's identity.", field=field_name, code="PAYER_REFUSED"
            ) from exc

    @staticmethod
    def _checkout_request(membership: Membership, donation_cents: int) -> CheckoutRequest:
        """Build the checkout intent of a membership (prefilled payer, return URLs)."""
        base = current_app.config["HELLOASSO_RETURN_BASE_URL"]
        return CheckoutRequest(
            amount_cents=membership.tier.price_cents + donation_cents,
            contains_donation=donation_cents > 0,
            item_name=f"{membership.tier.label} {membership.season}",
            first_name=membership.first_name,
            last_name=membership.last_name,
            email=membership.email,
            back_url=f"{base}/adherer/",
            error_url=f"{base}/adherer/?erreur=1",
            return_url=f"{base}/adherer/merci/",
            metadata={
                "membership_id": str(membership.id),
                "discord_id": str(membership.user_id),
                "tier_id": str(membership.tier_id),
                "season": str(membership.season),
                "donation_cents": str(donation_cents),
            },
        )

    # -- Confirmation -----------------------------------------------------------

    def confirm_checkout(self, checkout_intent_id: int) -> Membership | None:
        """Re-read a checkout intent from HelloAsso and apply what it says (commits).

        Idempotent: a payment is only ever activated once. A paid one is re-read
        for a refund; a refunded one is left as it is.

        Args:
            checkout_intent_id: HelloAsso's checkout intent id.

        Returns:
            The membership paid for, or None when the intent is not one of ours.

        Raises:
            PaymentProviderError: If HelloAsso cannot be reached (try again later).
        """
        payment = self.repo.find_payment_by_intent(checkout_intent_id)
        if payment is None or self.helloasso is None:
            db.session.rollback()
            logger.info(f"Checkout {checkout_intent_id} is not a known membership payment")
            return None
        previous_state = payment.state
        if previous_state != PAYMENT_STATE_REFUNDED:
            intent = self.helloasso.get_checkout_intent(checkout_intent_id)
            self._apply_intent(payment, intent)
        membership = payment.membership
        db.session.commit()
        if payment.state != previous_state:
            cache.delete(KEY_FIGURES_CACHE_KEY)  # the site's member count
        return membership

    def _apply_intent(self, payment: Payment, intent: dict) -> None:
        """Settle a payment from the intent HelloAsso returned (no commit)."""
        metadata = intent.get("metadata") or {}
        if str(metadata.get("membership_id")) != str(payment.membership_id):
            logger.warning(f"Checkout {payment.checkout_intent_id}: metadata does not match")
            return
        order = intent.get("order")
        if not order:
            return  # not paid (yet)
        states = {p.get("state") for p in order.get("payments") or []}
        payment.order_id = order.get("id")
        payment.raw_payload = intent
        if states & _PAID_STATES:
            if payment.state == PAYMENT_STATE_PENDING:
                self._activate(payment, order)
        elif states and states <= _REFUNDED_STATES:
            self._refund(payment)

    def _activate(self, payment: Payment, order: dict) -> None:
        """Mark a payment paid, its membership active, and grant the role (no commit)."""
        membership = payment.membership
        payer = order.get("payer") or {}
        membership.first_name = payer.get("firstName") or membership.first_name
        membership.last_name = payer.get("lastName") or membership.last_name
        membership.email = payer.get("email") or membership.email
        payment.state = PAYMENT_STATE_PAID
        membership.activated_at = now_utc()  # this payment's date, even after a refund
        self._set_status(membership, MEMBERSHIP_STATUS_ACTIVE)
        self.outbox.enqueue("welcome_member", {"membership_id": membership.id})
        logger.info(f"Membership {membership.id} activated (order {payment.order_id})")

    def _refund(self, payment: Payment) -> None:
        """Mark a payment and its membership refunded, and take the role back (no commit)."""
        membership = payment.membership
        was_active = membership.status == MEMBERSHIP_STATUS_ACTIVE
        payment.state = PAYMENT_STATE_REFUNDED
        membership.status = MEMBERSHIP_STATUS_REFUNDED
        if was_active:
            self.outbox.enqueue("revoke_membership_role", {"membership_id": membership.id})
        logger.info(f"Membership {membership.id} refunded (order {payment.order_id})")

    def handle_notification(self, payload: dict, client_address: str | None) -> Membership | None:
        """Handle a HelloAsso webhook call: find the checkout it is about, re-read it.

        The payload only says *which* checkout to look at: ``data.checkoutIntentId``,
        or else the membership id of its ``metadata`` (its checkout still waiting,
        else its paid one, which a refund notification is about).

        Args:
            payload: The webhook's JSON body.
            client_address: The caller's address: the webhook is public, so its
                calls are counted per address.

        Returns:
            The membership concerned, or None when the call is not about one.

        Raises:
            PaymentProviderError: If HelloAsso cannot be reached (it will call again).
            RateLimitedError: If this address called too often lately.
        """
        self.rate_limits.hit_from_address(PAYMENT_WEBHOOK_LIMIT, client_address)
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        intent_id = data.get("checkoutIntentId")
        if intent_id is None:
            metadata = payload.get("metadata") or data.get("metadata") or {}
            intent_id = self._intent_of(metadata.get("membership_id"))
        try:
            intent_id = int(intent_id)
        except TypeError, ValueError:
            logger.info(f"HelloAsso notification ignored ({payload.get('eventType')})")
            return None
        return self.confirm_checkout(intent_id)

    def _intent_of(self, membership_id) -> int | None:
        """Return the checkout a membership waits on, else its paid one, if any."""
        try:
            membership_id = int(membership_id)
        except TypeError, ValueError:
            return None
        payment = self.repo.find_latest_payment(
            membership_id, PAYMENT_STATE_PENDING
        ) or self.repo.find_latest_payment(membership_id, PAYMENT_STATE_PAID)
        return payment.checkout_intent_id if payment else None

    def confirm_own_checkout(self, user_id: str, checkout_intent_id: int) -> Membership | None:
        """Confirm a checkout from its return page, for the member who paid only.

        Args:
            user_id: Discord id of the logged-in member.
            checkout_intent_id: The ``checkoutIntentId`` of the return URL.

        Returns:
            The membership, or None when the checkout is not this member's.

        Raises:
            PaymentProviderError: If HelloAsso cannot be reached.
            RateLimitedError: If the member confirmed too many checkouts lately.
        """
        self.rate_limits.hit(PAYMENT_LIMIT, user_id)  # before the payment's row lock
        payment = self.repo.find_payment_by_intent(checkout_intent_id)
        if payment is None or payment.membership.user_id != user_id:
            db.session.rollback()
            return None
        return self.confirm_checkout(checkout_intent_id)

    def sync_pending(self) -> int:
        """Re-read the checkouts of the last days still waiting (lost webhooks).

        Returns:
            How many memberships were confirmed paid.
        """
        if self.helloasso is None:
            return 0
        intents = self.repo.find_pending_intents(
            PAYMENT_PROVIDER_HELLOASSO, now_utc() - SYNC_WINDOW
        )
        db.session.rollback()
        confirmed = 0
        for intent_id in intents:
            membership = self.confirm_checkout(intent_id)
            # Only this checkout turning paid counts: an abandoned checkout of a
            # membership another one paid is re-read too, and changes nothing.
            confirmed += any(
                p.checkout_intent_id == intent_id and p.state == PAYMENT_STATE_PAID
                for p in (membership.payments if membership else [])
            )
        return confirmed

    # -- Season end -------------------------------------------------------------

    def expire_ended(self) -> int:
        """Expire the memberships past their season's grace month; take their role back.

        Returns:
            How many memberships expired.
        """
        today = to_local(now_utc()).date()
        ended = self.repo.list_active_ended_before(today - timedelta(days=MEMBERSHIP_GRACE_DAYS))
        for membership in ended:
            membership.status = MEMBERSHIP_STATUS_EXPIRED
            self.outbox.enqueue("revoke_membership_role", {"membership_id": membership.id})
        db.session.commit()
        if ended:
            logger.info(f"{len(ended)} membership(s) expired")
        return len(ended)

    def erase_old_identities(self) -> int:
        """Erase the members' identity of the seasons ended over the retention period.

        Names, email, Discord id and HelloAsso's copy of the order go; the season,
        status, dates and amounts stay for the accounts.

        Returns:
            How many memberships were erased.
        """
        last_season = current_season() - MEMBERSHIP_IDENTITY_RETENTION_YEARS - 1
        memberships = self.repo.list_identified_until(last_season)
        for membership in memberships:
            membership.first_name = membership.last_name = membership.email = ""
            membership.user_id = None
            for payment in membership.payments:
                payment.raw_payload = None
        db.session.commit()
        if memberships:
            logger.info(f"Identity erased from {len(memberships)} membership(s)")
        return len(memberships)

    # -- Tiers ------------------------------------------------------------------

    def list_tiers(self) -> list[MembershipTier]:
        """Return every tier, newest season first."""
        return self.tier_repo.base_query().all()

    def create_tier(
        self, season: int, price_cents: int, label: str | None = None
    ) -> MembershipTier:
        """Open a season's tier and have the bot create its « Adhérent·es » role.

        A season's first tier is also announced in the members' channel.

        Args:
            season: Calendar year.
            price_cents: Price in euro cents (positive).
            label: Name shown to members; « Adhésion » by default.

        Returns:
            The new tier.

        Raises:
            ValidationError: If the season, price or label is invalid or taken.
        """
        label = (label or MEMBERSHIP_DEFAULT_TIER_LABEL).strip()
        if not 2000 <= int(season) <= 2100:
            raise ValidationError("Season must be a year.", field="season")
        if int(price_cents) <= 0:
            raise ValidationError("Price must be positive.", field="price_cents")
        if not label or len(label) > 128:
            raise ValidationError("Label is required (at most 128).", field="label")
        if self.tier_repo.find_by_season_label(season, label):
            raise ValidationError("This season already has this tier.", field="label")
        first_of_season = not self.tier_repo.has_season(int(season))
        tier = self.tier_repo.add(
            MembershipTier(season=int(season), label=label, price_cents=int(price_cents))
        )
        self.outbox.enqueue("create_membership_role", {"tier_id": tier.id})
        if first_of_season:
            self.outbox.enqueue("announce_membership_season", {"tier_id": tier.id})
        db.session.commit()
        ShowcaseService.purge_site_pages()
        logger.info(f"Membership tier {tier.id} created for season {season}")
        return tier

    def update_tier(self, tier_id: int, data: dict) -> MembershipTier:
        """Change a tier's price, label, text or rules link, or open / close it.

        Args:
            tier_id: Tier id.
            data: Any of ``price_cents``, ``label``, ``description`` and ``site_text``
                (Markdown, empty clears it), ``rules_url`` (absolute https, empty clears
                it), ``is_active``.

        Returns:
            The updated tier.

        Raises:
            NotFoundError: If the tier does not exist.
            ValidationError: If a value is invalid.
        """
        tier = self.tier_repo.get_by_id(tier_id)
        if tier is None:
            raise NotFoundError(
                "Tier not found.", resource_type="membership_tier", resource_id=tier_id
            )
        if "price_cents" in data:
            if int(data["price_cents"]) <= 0:
                raise ValidationError("Price must be positive.", field="price_cents")
            tier.price_cents = int(data["price_cents"])
        if "label" in data:
            label = (data["label"] or "").strip()
            if not label or len(label) > 128:
                raise ValidationError("Label is required (at most 128).", field="label")
            tier.label = label
        for text_field in ("description", "site_text"):
            if text_field in data:
                setattr(tier, text_field, _clean_tier_text(data[text_field], text_field))
        if "rules_url" in data:
            tier.rules_url = _clean_rules_url(data["rules_url"])
        if "is_active" in data:
            tier.is_active = bool(data["is_active"])
        db.session.commit()
        ShowcaseService.purge_site_pages()
        return tier

    @staticmethod
    def site_text(tier: MembershipTier) -> str:
        """Return the tier's public site « Adhérez » text, its season and price filled in.

        Args:
            tier: The tier the site advertises.

        Returns:
            Markdown: the tier's own text, or the default one, with ``{saison}`` and
            ``{prix}`` replaced.
        """
        text = tier.site_text or TIER_SITE_TEXT_DEFAULT
        return text.replace("{saison}", str(tier.season)).replace(
            "{prix}", _format_price(tier.price_cents)
        )

    # -- Admin ------------------------------------------------------------------

    def list_season(self, season: int, status: str | None, page: int, per_page: int):
        """Return a season's memberships (admin list).

        Args:
            season: Calendar year.
            status: A ``MEMBERSHIP_STATUSES`` value, or None for all.
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of Membership instances.
        """
        return self.repo.paginate_season(season, status, page, per_page)

    def export_season(
        self, season: int, status: str | None, exported_by: str
    ) -> list[MembershipExportRow]:
        """Return a season's memberships as the rows of the admins' CSV export.

        Args:
            season: Calendar year.
            status: A ``MEMBERSHIP_STATUSES`` value, or None for all.
            exported_by: Discord id of the admin exporting (logged: personal data).

        Returns:
            One row per membership, by last name.
        """
        memberships = self.repo.list_season(season, status)
        logger.info(
            f"Memberships {season} ({status or 'all'}) exported by user "
            f"{sanitize_log_value(exported_by)}: {len(memberships)} row(s)"
        )
        return [MembershipExportRow.of(membership) for membership in memberships]

    def add_member(self, entry: ManualMembership, added_by: str) -> Membership:
        """Record a membership paid outside HelloAsso: active at once (commits).

        With a Discord account, the season's role and the welcome follow.

        Args:
            entry: Season, identity, payment and the member's Discord id if any.
            added_by: Discord id of the admin (logged).

        Returns:
            The new membership.

        Raises:
            ValidationError: If the season has no tier, a value is invalid, the account
                is unknown or already has a membership that season.
        """
        identity = _clean_identity(entry.identity)
        tier = self.tier_repo.find_first_of_season(int(entry.season))
        if tier is None:
            raise ValidationError("This season has no tier.", field="season")
        _check_manual_payment(entry)
        if entry.user_id is not None:
            self._check_new_member(entry.user_id, tier.season)
        membership = Membership(user_id=entry.user_id, tier=tier, season=tier.season)
        for name in ("first_name", "last_name", "email"):
            setattr(membership, name, getattr(identity, name))
        membership.payments.append(
            Payment(
                provider=PAYMENT_PROVIDER_MANUAL,
                method=entry.method,
                amount_cents=int(entry.amount_cents),
                donation_cents=int(entry.donation_cents),
                state=PAYMENT_STATE_PAID,
            )
        )
        db.session.add(membership)
        db.session.flush()
        self._set_status(membership, MEMBERSHIP_STATUS_ACTIVE)
        if membership.user_id:
            self.outbox.enqueue("welcome_member", {"membership_id": membership.id})
        db.session.commit()
        cache.delete(KEY_FIGURES_CACHE_KEY)
        logger.info(
            f"Membership {membership.id} ({entry.method}) added by user "
            f"{sanitize_log_value(added_by)}"
        )
        return membership

    def _check_new_member(self, user_id: str, season: int) -> None:
        """Refuse an unknown account, or one with a membership that season."""
        if UserRepository().get_by_id(user_id) is None:
            raise ValidationError("Unknown member.", field="user_id")
        if self.repo.find_for_user(user_id, season) is not None:
            raise ValidationError(
                "This member already has a membership this season.", field="user_id"
            )

    def update_member(self, membership_id: int, data: dict, updated_by: str) -> Membership:
        """Correct a membership's identity or change its status (commits).

        Becoming active grants the season's role; leaving it takes the role back.

        Args:
            membership_id: Membership id.
            data: Any of ``first_name``, ``last_name``, ``email``, ``status``.
            updated_by: Discord id of the admin (logged).

        Returns:
            The membership.

        Raises:
            NotFoundError: If the membership does not exist.
            ValidationError: If a value is invalid (``pending`` is HelloAsso's only).
        """
        membership = self.repo.get_by_id(membership_id)
        if membership is None:
            raise NotFoundError(
                "Membership not found.", resource_type="membership", resource_id=membership_id
            )
        identity = _clean_identity(
            MemberIdentity(
                **{
                    name: data.get(name, getattr(membership, name))
                    for name in ("first_name", "last_name", "email")
                }
            )
        )
        status = data.get("status", membership.status)
        if status != membership.status and status not in MEMBERSHIP_ADMIN_STATUSES:
            raise ValidationError("Unknown status.", field="status")
        for name in ("first_name", "last_name", "email"):
            setattr(membership, name, getattr(identity, name))
        changed = self._set_status(membership, status)
        db.session.commit()
        if changed:
            cache.delete(KEY_FIGURES_CACHE_KEY)
        logger.info(
            f"Membership {membership.id} updated by user {sanitize_log_value(updated_by)}"
            + (f": now {status}" if changed else "")
        )
        return membership

    def _set_status(self, membership: Membership, status: str) -> bool:
        """Move a membership to a status, the role following (no commit).

        Returns:
            Whether the status changed.
        """
        if status == membership.status:
            return False
        if status == MEMBERSHIP_STATUS_ACTIVE:
            membership.activated_at = membership.activated_at or now_utc()
            membership.expires_on = date(membership.season, 12, 31)
            self.outbox.enqueue("grant_membership_role", {"membership_id": membership.id})
        elif membership.status == MEMBERSHIP_STATUS_ACTIVE:
            self.outbox.enqueue("revoke_membership_role", {"membership_id": membership.id})
        membership.status = status
        return True

    def current_offer(self) -> MembershipTier | None:
        """Return the tier the site advertises: the earliest open season, this year or next.

        Returns:
            The open tier, or None when joining is closed (or HelloAsso not configured).
        """
        if not self.helloasso:
            return None
        this_year = current_season()
        for season in (this_year, this_year + 1):
            tier = self.tier_repo.find_active(season)
            if tier is not None:
                return tier
        return None

    def count_active(self, season: int | None = None) -> int:
        """Count the active members of a season (the current one by default).

        Args:
            season: Calendar year, or None for the current season.

        Returns:
            The count.
        """
        return self.repo.count_active(season or current_season())
