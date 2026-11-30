"""Membership repositories: tiers, memberships and payments (queries only, no commits)."""

from datetime import date, datetime

from sqlalchemy import or_
from sqlalchemy.orm import selectinload

from config.constants import MEMBERSHIP_STATUS_ACTIVE, PAYMENT_STATE_PENDING
from core.models import Infraction, Membership, MembershipTier, Payment, UserTrophy
from core.repositories.base import BaseRepository, Pagination, paginate_query


class MembershipTierRepository(BaseRepository[MembershipTier]):
    """Data access for membership tiers."""

    model_class = MembershipTier

    def base_query(self):
        """Return all tiers, newest season first."""
        return self.session.query(MembershipTier).order_by(
            MembershipTier.season.desc(), MembershipTier.label
        )

    def find_active(self, season: int) -> MembershipTier | None:
        """Return the season's tier members may join with, if any.

        Args:
            season: Calendar year.

        Returns:
            The first active tier of that season, or None.
        """
        return (
            self.session.query(MembershipTier)
            .filter(MembershipTier.season == season, MembershipTier.is_active.is_(True))
            .order_by(MembershipTier.id)
            .first()
        )

    def find_first_of_season(self, season: int) -> MembershipTier | None:
        """Return a season's first tier, open or closed, if any.

        Args:
            season: Calendar year.

        Returns:
            The tier, or None.
        """
        return (
            self.session.query(MembershipTier)
            .filter(MembershipTier.season == season)
            .order_by(MembershipTier.id)
            .first()
        )

    def find_with_role(self, season: int) -> MembershipTier | None:
        """Return a season's tier whose Discord role exists, if any.

        Args:
            season: Calendar year.

        Returns:
            The tier, or None.
        """
        return (
            self.session.query(MembershipTier)
            .filter(MembershipTier.season == season, MembershipTier.discord_role_id.isnot(None))
            .order_by(MembershipTier.id)
            .first()
        )

    def has_season(self, season: int) -> bool:
        """Tell whether a season has a tier at all.

        Args:
            season: Calendar year.

        Returns:
            True when at least one tier covers that season.
        """
        return (
            self.session.query(MembershipTier.id).filter(MembershipTier.season == season).first()
            is not None
        )

    def find_by_season_label(self, season: int, label: str) -> MembershipTier | None:
        """Return the tier of a season with this label, if any.

        Args:
            season: Calendar year.
            label: Tier label.

        Returns:
            The tier, or None.
        """
        return (
            self.session.query(MembershipTier)
            .filter(MembershipTier.season == season, MembershipTier.label == label)
            .one_or_none()
        )


class MembershipRepository(BaseRepository[Membership]):
    """Data access for memberships and their payments."""

    model_class = Membership

    def base_query(self):
        """Return all memberships, newest first."""
        return self.session.query(Membership).order_by(Membership.created_at.desc())

    def find_for_user(self, user_id: str, season: int) -> Membership | None:
        """Return a member's membership of a season, whatever its status.

        Args:
            user_id: Discord id.
            season: Calendar year.

        Returns:
            The membership, or None.
        """
        return (
            self.session.query(Membership)
            .filter(Membership.user_id == user_id, Membership.season == season)
            .one_or_none()
        )

    def paginate_season(
        self, season: int, status: str | None, page: int = 1, per_page: int = 25
    ) -> Pagination:
        """Return a season's memberships, optionally of one status.

        Args:
            season: Calendar year.
            status: A ``MEMBERSHIP_STATUSES`` value, or None for all.
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of Membership instances, by last name.
        """
        return paginate_query(self._season_query(season, status), page, per_page)

    def list_season(self, season: int, status: str | None) -> list[Membership]:
        """Return all of a season's memberships, optionally of one status (the export).

        Args:
            season: Calendar year.
            status: A ``MEMBERSHIP_STATUSES`` value, or None for all.

        Returns:
            Membership instances by last name, their user and payments loaded.
        """
        return (
            self._season_query(season, status)
            .options(selectinload(Membership.user), selectinload(Membership.payments))
            .all()
        )

    def _season_query(self, season: int, status: str | None):
        """A season's memberships of a status (all when None), by last name."""
        query = self.session.query(Membership).filter(Membership.season == season)
        if status:
            query = query.filter(Membership.status == status)
        return query.order_by(Membership.last_name, Membership.first_name)

    def count_active(self, season: int) -> int:
        """Count a season's active memberships.

        Args:
            season: Calendar year.

        Returns:
            The number of active memberships.
        """
        return (
            self.session.query(Membership)
            .filter(Membership.season == season, Membership.status == MEMBERSHIP_STATUS_ACTIVE)
            .count()
        )

    def find_payment_by_intent(self, checkout_intent_id: int) -> Payment | None:
        """Return the payment of a HelloAsso checkout intent, row-locked, if any.

        The lock serialises the webhook, the return page and the sync job, which may
        all confirm the same payment at once.

        Args:
            checkout_intent_id: HelloAsso's checkout intent id.

        Returns:
            The payment, or None.
        """
        return (
            self.session.query(Payment)
            .filter(Payment.checkout_intent_id == checkout_intent_id)
            .with_for_update()
            .one_or_none()
        )

    def find_latest_payment(self, membership_id: int, state: str) -> Payment | None:
        """Return a membership's most recent payment in a state, if any.

        Args:
            membership_id: Membership id.
            state: A ``PAYMENT_STATE_*`` value.

        Returns:
            The payment, or None.
        """
        return (
            self.session.query(Payment)
            .filter(Payment.membership_id == membership_id, Payment.state == state)
            .order_by(Payment.id.desc())
            .first()
        )

    def list_active_ended_before(self, day: date) -> list[Membership]:
        """Return the active memberships whose season ended before a day.

        Args:
            day: First day a membership must still run on to be left out.

        Returns:
            The memberships, oldest first.
        """
        return (
            self.session.query(Membership)
            .options(selectinload(Membership.tier))
            .filter(Membership.status == MEMBERSHIP_STATUS_ACTIVE, Membership.expires_on < day)
            .order_by(Membership.id)
            .all()
        )

    def list_identified_until(self, season: int) -> list[Membership]:
        """Return the memberships up to a season that still hold their member's identity.

        Args:
            season: Last season included.

        Returns:
            The memberships, with their payments, oldest first.
        """
        return (
            self.session.query(Membership)
            .options(selectinload(Membership.payments))
            .filter(
                Membership.season <= season,
                or_(
                    Membership.user_id.isnot(None),
                    Membership.email != "",
                    Membership.last_name != "",
                    Membership.first_name != "",
                ),
            )
            .order_by(Membership.id)
            .all()
        )

    def find_pending_intents(self, provider: str, since: datetime) -> list[int]:
        """Return the checkout intents of a provider still waiting, started since a date.

        Args:
            provider: ``PAYMENT_PROVIDER_*`` value.
            since: Oldest checkout start considered (aware datetime).

        Returns:
            Checkout intent ids, oldest first.
        """
        rows = (
            self.session.query(Payment.checkout_intent_id)
            .filter(
                Payment.provider == provider,
                Payment.state == PAYMENT_STATE_PENDING,
                Payment.checkout_intent_id.isnot(None),
                Payment.created_at >= since,
            )
            .order_by(Payment.id)
            .all()
        )
        return [row[0] for row in rows]

    def add_payment(self, payment: Payment) -> Payment:
        """Add a payment to the session (flushed, not committed).

        Args:
            payment: The new payment.

        Returns:
            The payment, with its id.
        """
        self.session.add(payment)
        self.session.flush()
        return payment

    def has_badge(self, user_id: str, trophy_ids: tuple[int, ...]) -> bool:
        """Whether a member holds at least one of these badges.

        Args:
            user_id: Discord id.
            trophy_ids: Badge ids that count.

        Returns:
            True when one of them was earned at least once.
        """
        return (
            self.session.query(UserTrophy.user_id)
            .filter(
                UserTrophy.user_id == user_id,
                UserTrophy.trophy_id.in_(trophy_ids),
                UserTrophy.quantity > 0,
            )
            .first()
            is not None
        )

    def has_infraction_since(self, user_id: str, min_severity: int, since: datetime) -> bool:
        """Whether a member received an infraction this severe since a date.

        Args:
            user_id: Discord id.
            min_severity: Lowest severity that counts.
            since: Start of the window (aware datetime).

        Returns:
            True when there is one.
        """
        return (
            self.session.query(Infraction.id)
            .filter(
                Infraction.user_id == user_id,
                Infraction.severity >= min_severity,
                Infraction.created_at >= since,
            )
            .first()
            is not None
        )
