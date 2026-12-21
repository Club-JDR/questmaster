"""Gratitude repository: the campaigns and their letters (rows of the kudos table)."""

from datetime import datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import joinedload
from sqlalchemy.sql.elements import ColumnElement

from config.constants import LETTER_APPROVED, LETTER_PENDING, LETTER_REJECTED
from core.models import GratitudeCampaign, Kudos
from core.repositories.base import BaseRepository, Pagination, paginate_query


def delivered_to_receiver() -> ColumnElement[bool]:
    """The SQL condition of a kudos row its receiver may read.

    A kudos always; a letter once its campaign is delivered, unless rejected,
    and approved first in a moderated campaign.

    Returns:
        The condition, on ``Kudos``.
    """
    delivered = select(GratitudeCampaign.id).where(GratitudeCampaign.delivered_at.is_not(None))
    unmoderated = delivered.where(GratitudeCampaign.moderated.is_(False))
    return or_(
        Kudos.campaign_id.is_(None),
        and_(
            Kudos.rejected_at.is_(None),
            or_(
                Kudos.campaign_id.in_(unmoderated),
                and_(Kudos.approved_at.is_not(None), Kudos.campaign_id.in_(delivered)),
            ),
        ),
    )


def _status_condition(status: str) -> ColumnElement[bool]:
    """The SQL condition of a letter's moderation status (one of ``LETTER_STATUSES``)."""
    if status == LETTER_APPROVED:
        return Kudos.approved_at.is_not(None)
    if status == LETTER_REJECTED:
        return Kudos.rejected_at.is_not(None)
    return and_(Kudos.approved_at.is_(None), Kudos.rejected_at.is_(None))


class GratitudeCampaignRepository(BaseRepository[GratitudeCampaign]):
    """Data access for gratitude campaigns (query-only, no commits)."""

    model_class = GratitudeCampaign

    def base_query(self):
        """Every campaign, the latest to open first."""
        return self.session.query(GratitudeCampaign).order_by(
            GratitudeCampaign.opens_at.desc(), GratitudeCampaign.id.desc()
        )

    def listed(self, opened_by: datetime | None) -> list[GratitudeCampaign]:
        """The campaigns, the latest to open first.

        Args:
            opened_by: Only those open by then (None: all, the upcoming ones too).

        Returns:
            The campaigns.
        """
        query = self.base_query()
        if opened_by is not None:
            query = query.filter(GratitudeCampaign.opens_at <= opened_by)
        return query.all()

    def open_at(self, when: datetime) -> list[GratitudeCampaign]:
        """The campaigns open for writing at an instant, the first to close first.

        Args:
            when: The instant.

        Returns:
            The campaigns.
        """
        return (
            self.session.query(GratitudeCampaign)
            .filter(GratitudeCampaign.opens_at <= when, GratitudeCampaign.closes_at > when)
            .order_by(GratitudeCampaign.closes_at, GratitudeCampaign.id)
            .all()
        )

    def due_for_delivery(self, when: datetime) -> list[GratitudeCampaign]:
        """The campaigns whose delivery time has come and which are not delivered yet.

        Args:
            when: The instant.

        Returns:
            The campaigns.
        """
        return (
            self.session.query(GratitudeCampaign)
            .filter(
                GratitudeCampaign.delivered_at.is_(None), GratitudeCampaign.delivers_at <= when
            )
            .all()
        )

    def get_by_name(self, name: str) -> GratitudeCampaign | None:
        """The campaign of that name, if any.

        Args:
            name: The name, compared as is.

        Returns:
            The campaign, or None.
        """
        return self.session.query(GratitudeCampaign).filter_by(name=name).first()


class GratitudeLetterRepository(BaseRepository[Kudos]):
    """Data access for gratitude letters, the kudos rows of a campaign (no commits)."""

    model_class = Kudos

    def _with_people(self):
        return self.session.query(Kudos).options(
            joinedload(Kudos.giver), joinedload(Kudos.receiver), joinedload(Kudos.campaign)
        )

    def get_letter(self, letter_id: int) -> Kudos | None:
        """A letter by id (None for a kudos or nothing).

        Args:
            letter_id: The id.

        Returns:
            The letter, or None.
        """
        return (
            self._with_people()
            .filter(Kudos.id == letter_id, Kudos.campaign_id.is_not(None))
            .first()
        )

    def find(self, campaign_id: int, giver_id: str, receiver_id: str) -> Kudos | None:
        """The letter a member wrote another in a campaign, if any.

        Args:
            campaign_id: The campaign.
            giver_id: Who wrote it.
            receiver_id: Who it is for.

        Returns:
            The letter, or None.
        """
        return (
            self.session.query(Kudos)
            .filter_by(campaign_id=campaign_id, giver_id=giver_id, receiver_id=receiver_id)
            .first()
        )

    def written(self, campaign_id: int, giver_id: str) -> list[Kudos]:
        """The letters a member wrote in a campaign, the latest first.

        Args:
            campaign_id: The campaign.
            giver_id: The member.

        Returns:
            The letters, the receiver loaded.
        """
        return (
            self._with_people()
            .filter(Kudos.campaign_id == campaign_id, Kudos.giver_id == giver_id)
            .order_by(Kudos.created_at.desc(), Kudos.id.desc())
            .all()
        )

    def count_written(self, campaign_id: int, giver_id: str) -> int:
        """How many letters a member wrote in a campaign.

        Args:
            campaign_id: The campaign.
            giver_id: The member.

        Returns:
            The count.
        """
        return (
            self.session.query(func.count(Kudos.id))
            .filter(Kudos.campaign_id == campaign_id, Kudos.giver_id == giver_id)
            .scalar()
        )

    def received(self, receiver_id: str) -> list[Kudos]:
        """The letters delivered to a member, the latest campaign first.

        Args:
            receiver_id: The member.

        Returns:
            The letters, the giver and campaign loaded; a campaign's letters
            follow each other, the oldest first.
        """
        return (
            self._with_people()
            .join(GratitudeCampaign, GratitudeCampaign.id == Kudos.campaign_id)
            .filter(Kudos.receiver_id == receiver_id, delivered_to_receiver())
            .order_by(
                GratitudeCampaign.delivered_at.desc(),
                GratitudeCampaign.id.desc(),
                Kudos.created_at,
                Kudos.id,
            )
            .all()
        )

    def of_campaign(
        self, campaign_id: int, status: str | None, page: int, per_page: int
    ) -> Pagination:
        """A campaign's letters for the admins, the oldest first.

        Args:
            campaign_id: The campaign.
            status: Only those of that moderation status (None: all).
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of letters, the giver and receiver loaded.
        """
        query = self._with_people().filter(Kudos.campaign_id == campaign_id)
        if status:
            query = query.filter(_status_condition(status))
        return paginate_query(query.order_by(Kudos.created_at, Kudos.id), page, per_page)

    def pending(self, campaign_id: int) -> list[Kudos]:
        """A campaign's letters waiting for the admins.

        Args:
            campaign_id: The campaign.

        Returns:
            The letters.
        """
        return (
            self.session.query(Kudos)
            .filter(Kudos.campaign_id == campaign_id, _status_condition(LETTER_PENDING))
            .all()
        )

    def count_to_moderate(self) -> int:
        """How many letters wait for the admins, every moderated campaign not delivered yet.

        Returns:
            The number of letters neither approved nor rejected.
        """
        return (
            self.session.query(func.count(Kudos.id))
            .join(GratitudeCampaign, Kudos.campaign_id == GratitudeCampaign.id)
            .filter(
                GratitudeCampaign.moderated.is_(True),
                GratitudeCampaign.delivered_at.is_(None),
                _status_condition(LETTER_PENDING),
            )
            .scalar()
        )

    def count_by_status(self, campaign_id: int) -> dict[str, int]:
        """How many letters of a campaign wait, were approved, were rejected.

        Args:
            campaign_id: The campaign.

        Returns:
            A count per moderation status, every status present.
        """
        counts = {}
        for status in (LETTER_PENDING, LETTER_APPROVED, LETTER_REJECTED):
            counts[status] = (
                self.session.query(func.count(Kudos.id))
                .filter(Kudos.campaign_id == campaign_id, _status_condition(status))
                .scalar()
            )
        return counts

    def delivery_counts(self, campaign_id: int) -> tuple[int, int]:
        """How many letters of a delivered campaign reach their receiver, and how many receivers.

        Args:
            campaign_id: The campaign.

        Returns:
            ``(letters, receivers)``.
        """
        letters, receivers = (
            self.session.query(func.count(Kudos.id), func.count(func.distinct(Kudos.receiver_id)))
            .filter(Kudos.campaign_id == campaign_id, delivered_to_receiver())
            .one()
        )
        return letters, receivers
