"""Membership models: a season's tier, a member's membership and its payments."""

from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import JSONB

from config.constants import MEMBERSHIP_STATUS_PENDING, PAYMENT_STATE_PENDING
from core.extensions import db
from core.models.base import SerializableMixin


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MembershipTier(db.Model, SerializableMixin):
    """What joining costs for a season (a calendar year).

    Attributes:
        id: Primary key.
        season: The calendar year the tier covers.
        label: Name shown to the member and on HelloAsso.
        price_cents: Price in euro cents.
        description: What membership gives (Markdown), shown before paying.
        rules_url: The internal rules the member accepts (their Discord post), if any.
        site_text: The public site's home page « Adhérez » text (Markdown, with
            ``{saison}`` and ``{prix}``), or None for the default one.
        is_active: Whether members may join with it now.
        discord_role_id: The season's « Adhérent·es <season> » role, created by the bot.
        created_at: When it was created.
    """

    __tablename__ = "membership_tier"

    _exclude_fields = []
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    season = db.Column(db.Integer, nullable=False)
    label = db.Column(db.String(128), nullable=False)
    price_cents = db.Column(db.Integer, nullable=False)
    description = db.Column(db.Text(), nullable=True)
    rules_url = db.Column(db.String(500), nullable=True)
    site_text = db.Column(db.Text(), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default="true")
    discord_role_id = db.Column(db.String(), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=_utcnow, nullable=False)

    __table_args__ = (
        db.UniqueConstraint("season", "label", name="uq_membership_tier_season_label"),
    )

    def __repr__(self):
        return f"<MembershipTier id={self.id} season={self.season} label={self.label!r}>"


class Membership(db.Model, SerializableMixin):
    """A member's membership for one season.

    Created ``pending`` when the checkout starts; the verified payment makes it
    ``active``. The identity is what HelloAsso's order says once paid (the form's
    values until then).

    Attributes:
        id: Primary key.
        user_id: The member's Discord id (null only for manual entries).
        tier_id: The tier joined.
        season: The tier's season, copied for the one-per-season rule.
        status: One of ``MEMBERSHIP_STATUSES``.
        first_name: Payer's first name.
        last_name: Payer's last name.
        email: Payer's email address.
        rules_accepted_at: When the member accepted the internal rules
            (the last checkout started).
        activated_at: When the payment was confirmed.
        expires_on: Last day of the season.
        created_at: When the checkout started.
    """

    __tablename__ = "membership"

    _exclude_fields = []
    _relationship_fields = ["user", "tier", "payments"]

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True, index=True
    )
    tier_id = db.Column(db.Integer, db.ForeignKey("membership_tier.id"), nullable=False)
    season = db.Column(db.Integer, nullable=False, index=True)
    status = db.Column(
        db.String(16),
        nullable=False,
        default=MEMBERSHIP_STATUS_PENDING,
        server_default=MEMBERSHIP_STATUS_PENDING,
    )
    first_name = db.Column(db.String(128), nullable=False)
    last_name = db.Column(db.String(128), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    rules_accepted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    activated_at = db.Column(db.DateTime(timezone=True), nullable=True)
    expires_on = db.Column(db.Date(), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=_utcnow, nullable=False)

    user = db.relationship("User", passive_deletes=True)
    tier = db.relationship("MembershipTier")
    payments = db.relationship(
        "Payment", back_populates="membership", order_by="Payment.id", cascade="all, delete-orphan"
    )

    __table_args__ = (db.UniqueConstraint("user_id", "season", name="uq_membership_user_season"),)

    def __repr__(self):
        return f"<Membership id={self.id} user_id={self.user_id} season={self.season}>"


class Payment(db.Model, SerializableMixin):
    """A payment towards a membership (one HelloAsso checkout, or a manual entry).

    Attributes:
        id: Primary key.
        membership_id: The membership paid for.
        provider: ``helloasso`` or ``manual``.
        method: How a manual entry was paid (``PAYMENT_MANUAL_METHODS``), else None.
        checkout_intent_id: HelloAsso's checkout intent id.
        order_id: HelloAsso's order id, once paid.
        amount_cents: Amount in euro cents, the donation included.
        donation_cents: The part of it given as a donation to the club.
        state: ``pending``, ``paid`` or ``refunded``.
        raw_payload: The checkout intent as HelloAsso's API last returned it.
        created_at: When the checkout started.
        updated_at: Last change.
    """

    __tablename__ = "payment"

    _exclude_fields = ["raw_payload"]
    _relationship_fields = ["membership"]

    id = db.Column(db.Integer, primary_key=True)
    membership_id = db.Column(
        db.Integer, db.ForeignKey("membership.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider = db.Column(db.String(16), nullable=False)
    method = db.Column(db.String(16), nullable=True)
    checkout_intent_id = db.Column(db.BigInteger(), nullable=True, unique=True)
    order_id = db.Column(db.BigInteger(), nullable=True, unique=True)
    amount_cents = db.Column(db.Integer, nullable=False)
    donation_cents = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    state = db.Column(
        db.String(16),
        nullable=False,
        default=PAYMENT_STATE_PENDING,
        server_default=PAYMENT_STATE_PENDING,
    )
    raw_payload = db.Column(JSONB, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    membership = db.relationship("Membership", back_populates="payments")

    def __repr__(self):
        return f"<Payment id={self.id} membership_id={self.membership_id} state={self.state}>"
