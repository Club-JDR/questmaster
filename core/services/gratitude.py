"""Gratitude letters: kind words members write each other during a campaign.

An admin (``gratitude.manage``) sets a campaign up: its name (the heading its
letters are shown under), colour, writing period, delivery time, whether
letters may be anonymous, how many a member may write (one for a Valentine's
Day) and whether each letter is approved before it is delivered. While the
campaign is open, a member writes at most one letter to each other member,
rewrites it (back to moderation) or withdraws it. At ``delivers_at`` the
scheduler delivers them all at once (an admin may do it sooner, once writing
closed): their receivers read them on their profile, as toasts first, and the
members' Discord channel hears of it. An anonymous letter hides its writer from
its receiver only. A letter is a ``Kudos`` row: the report and the removal by a
moderator are the kudos' ones.
"""

import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.exc import IntegrityError

from config.constants import (
    FORMER_MEMBER_ID,
    GRATITUDE_CLOSED,
    GRATITUDE_DELIVERED,
    GRATITUDE_INTRO_MAX_LENGTH,
    GRATITUDE_MESSAGE_MAX_LENGTH,
    GRATITUDE_OPEN,
    GRATITUDE_UPCOMING,
    LETTER_APPROVED,
    LETTER_PENDING,
    LETTER_REJECTED,
    LETTER_STATUSES,
)
from core.exceptions import (
    DuplicateLetterError,
    NotFoundError,
    ResourceInUseError,
    UnauthorizedError,
    ValidationError,
)
from core.extensions import db
from core.models import GratitudeCampaign, Kudos
from core.repositories.base import Pagination
from core.repositories.gratitude import GratitudeCampaignRepository, GratitudeLetterRepository
from core.repositories.user import UserRepository
from core.services.discord_outbox import GRATITUDE_DELIVERY_TASK, DiscordOutboxService
from core.services.rate_limit import KUDOS_LIMIT, RateLimitService
from core.utils.logger import sanitize_log_value
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)

LETTER_UNIQUE_CONSTRAINT = "uq_kudos_giver_campaign"

#: The fields of a campaign an admin sets, and the ones a delivered campaign keeps.
CAMPAIGN_FIELDS = (
    "name",
    "emoji",
    "color",
    "intro",
    "opens_at",
    "closes_at",
    "delivers_at",
    "moderated",
    "allow_anonymous",
    "max_letters",
)
_FIXED_ONCE_DELIVERED = ("moderated",)
_DATES = ("opens_at", "closes_at", "delivers_at")


def campaign_status(campaign: GratitudeCampaign, when: datetime) -> str:
    """What a campaign is going through at an instant.

    Args:
        campaign: The campaign.
        when: The instant.

    Returns:
        ``upcoming``, ``open`` (for writing), ``closed`` (waiting for delivery)
        or ``delivered``.
    """
    if campaign.delivered_at is not None:
        return GRATITUDE_DELIVERED
    if when < campaign.opens_at:
        return GRATITUDE_UPCOMING
    if when < campaign.closes_at:
        return GRATITUDE_OPEN
    return GRATITUDE_CLOSED


def letter_status(letter: Kudos) -> str:
    """A letter's moderation status (approved in a campaign without moderation).

    Args:
        letter: The letter.

    Returns:
        ``pending``, ``approved`` or ``rejected``.
    """
    if letter.rejected_at is not None:
        return LETTER_REJECTED
    if letter.approved_at is not None or not letter.campaign.moderated:
        return LETTER_APPROVED
    return LETTER_PENDING


def is_delivered(kudos: Kudos) -> bool:
    """Whether its receiver may read a kudos row: a kudos always, a letter once delivered.

    The Python twin of ``core.repositories.gratitude.delivered_to_receiver``.

    Args:
        kudos: The kudos or letter.

    Returns:
        Whether it reached its receiver.
    """
    if not kudos.is_letter:
        return True
    return kudos.campaign.delivered_at is not None and letter_status(kudos) == LETTER_APPROVED


@dataclass(frozen=True)
class LetterDraft:
    """A letter as its writer sends it: for whom, what, and whether anonymously."""

    receiver_id: str
    message: str | None
    anonymous: bool = False


def _clean_message(message: str | None) -> str:
    """A letter's text trimmed; refused when empty or too long."""
    cleaned = (message or "").strip()
    if not cleaned:
        raise ValidationError(
            "A letter needs a message.", field="message", code="MESSAGE_REQUIRED"
        )
    if len(cleaned) > GRATITUDE_MESSAGE_MAX_LENGTH:
        raise ValidationError(
            "Letter is too long.",
            field="message",
            code="MESSAGE_TOO_LONG",
            details={"limit": GRATITUDE_MESSAGE_MAX_LENGTH},
        )
    return cleaned


def _campaign_not_found(campaign_id: int) -> NotFoundError:
    return NotFoundError(
        "Campaign not found.", resource_type="GratitudeCampaign", resource_id=campaign_id
    )


def _letter_not_found(letter_id: int) -> NotFoundError:
    return NotFoundError("Letter not found.", resource_type="Letter", resource_id=letter_id)


def _closed() -> ValidationError:
    return ValidationError("The campaign is not open for writing.", code="CAMPAIGN_NOT_OPEN")


def _clean_campaign(data: dict) -> dict:
    """A campaign's fields trimmed and checked (dates in order, a positive limit)."""
    cleaned = {key: data[key] for key in CAMPAIGN_FIELDS if key in data}
    for key in ("name", "emoji", "intro"):
        if key in cleaned:
            cleaned[key] = (cleaned[key] or "").strip() or None
    if "name" in cleaned and not cleaned["name"]:
        raise ValidationError("A campaign needs a name.", field="name", code="NAME_REQUIRED")
    if len(cleaned.get("intro") or "") > GRATITUDE_INTRO_MAX_LENGTH:
        raise ValidationError(
            "Introduction is too long.",
            field="intro",
            code="MESSAGE_TOO_LONG",
            details={"limit": GRATITUDE_INTRO_MAX_LENGTH},
        )
    if cleaned.get("max_letters") is not None and cleaned["max_letters"] < 1:
        raise ValidationError(
            "A member may write one letter at least.", field="max_letters", code="INVALID_LIMIT"
        )
    return cleaned


def _check_dates(dates: dict) -> None:
    """Refuse a campaign closing before it opens, or delivered before it closes."""
    if dates["closes_at"] <= dates["opens_at"]:
        raise ValidationError(
            "Writing must close after it opens.", field="closes_at", code="INVALID_PERIOD"
        )
    if dates["delivers_at"] < dates["closes_at"]:
        raise ValidationError(
            "Letters are delivered once writing closed.",
            field="delivers_at",
            code="INVALID_PERIOD",
        )


class GratitudeService:
    """Set campaigns up, write, moderate and deliver gratitude letters."""

    def __init__(
        self,
        campaigns: GratitudeCampaignRepository | None = None,
        letters: GratitudeLetterRepository | None = None,
        outbox: DiscordOutboxService | None = None,
    ):
        self.campaigns = campaigns or GratitudeCampaignRepository()
        self.letters = letters or GratitudeLetterRepository()
        self.outbox = outbox or DiscordOutboxService()
        self.users = UserRepository()
        self.rate_limits = RateLimitService()

    # -------------------------------------------------------------- campaigns

    def listed(self, *, can_manage: bool) -> list[GratitudeCampaign]:
        """The campaigns, the latest to open first.

        Args:
            can_manage: Whether the caller holds ``gratitude.manage`` (who also
                sees the upcoming ones).

        Returns:
            The campaigns.
        """
        return self.campaigns.listed(None if can_manage else now_utc())

    def open_now(self) -> list[GratitudeCampaign]:
        """The campaigns open for writing now, the first to close first.

        Returns:
            The campaigns.
        """
        return self.campaigns.open_at(now_utc())

    def get(self, campaign_id: int, *, can_manage: bool = False) -> GratitudeCampaign:
        """A campaign (an upcoming one only to those who manage them).

        Args:
            campaign_id: The campaign.
            can_manage: Whether the caller holds ``gratitude.manage``.

        Returns:
            The campaign.

        Raises:
            NotFoundError: If it does not exist, or is upcoming and the caller
                does not manage the campaigns.
        """
        campaign = self.campaigns.get_by_id(campaign_id)
        if campaign is None:
            raise _campaign_not_found(campaign_id)
        if not can_manage and campaign_status(campaign, now_utc()) == GRATITUDE_UPCOMING:
            raise _campaign_not_found(campaign_id)
        return campaign

    def create(self, data: dict, actor_id: str) -> GratitudeCampaign:
        """Create a campaign.

        Args:
            data: Its fields (``CAMPAIGN_FIELDS``); the dates are required.
            actor_id: The admin, for the log.

        Returns:
            The campaign.

        Raises:
            ValidationError: If a field is wrong or the name is taken.
        """
        cleaned = _clean_campaign(data)
        self._check_name_free(cleaned.get("name"), None)
        _check_dates(cleaned)
        campaign = GratitudeCampaign(**cleaned)
        self.campaigns.add(campaign)
        db.session.commit()
        logger.info(
            "Gratitude campaign %s created by %s: %s",
            campaign.id,
            actor_id,
            sanitize_log_value(campaign.name),
        )
        return campaign

    def update(self, campaign_id: int, data: dict, actor_id: str) -> GratitudeCampaign:
        """Change a campaign (whether it is moderated stays, once delivered).

        Args:
            campaign_id: The campaign.
            data: The fields changed (``CAMPAIGN_FIELDS``).
            actor_id: The admin, for the log.

        Returns:
            The campaign.

        Raises:
            NotFoundError: If it does not exist.
            ValidationError: If a field is wrong, the name is taken, or the
                moderation changes once delivered (``CAMPAIGN_DELIVERED``).
        """
        campaign = self.get(campaign_id, can_manage=True)
        cleaned = _clean_campaign(data)
        if campaign.delivered_at is not None and any(
            key in cleaned and cleaned[key] != getattr(campaign, key)
            for key in _FIXED_ONCE_DELIVERED
        ):
            raise ValidationError(
                "The letters are delivered: their moderation stays.",
                field="moderated",
                code="CAMPAIGN_DELIVERED",
            )
        self._check_name_free(cleaned.get("name"), campaign.id)
        _check_dates({key: cleaned.get(key, getattr(campaign, key)) for key in _DATES})
        for key, value in cleaned.items():
            setattr(campaign, key, value)
        db.session.commit()
        logger.info("Gratitude campaign %s changed by %s", campaign.id, actor_id)
        return campaign

    def delete(self, campaign_id: int, actor_id: str) -> None:
        """Delete a campaign without letters.

        Args:
            campaign_id: The campaign.
            actor_id: The admin, for the log.

        Raises:
            NotFoundError: If it does not exist.
            ResourceInUseError: If letters were written in it.
        """
        campaign = self.get(campaign_id, can_manage=True)
        if self.letters.count_by_status(campaign.id) != dict.fromkeys(LETTER_STATUSES, 0):
            raise ResourceInUseError(
                "Letters were written in this campaign.",
                resource_type="GratitudeCampaign",
                resource_id=campaign_id,
            )
        self.campaigns.delete(campaign)
        db.session.commit()
        logger.info("Gratitude campaign %s deleted by %s", campaign_id, actor_id)

    def counts(self, campaign_id: int) -> dict[str, int]:
        """How many letters of a campaign wait, were approved, were rejected.

        Args:
            campaign_id: The campaign.

        Returns:
            A count per status (a campaign without moderation counts them all approved).
        """
        counts = self.letters.count_by_status(campaign_id)
        campaign = self.campaigns.get_by_id(campaign_id)
        if campaign is not None and not campaign.moderated:
            counts = {
                LETTER_PENDING: 0,
                LETTER_APPROVED: counts[LETTER_PENDING] + counts[LETTER_APPROVED],
                LETTER_REJECTED: counts[LETTER_REJECTED],
            }
        return counts

    # ----------------------------------------------------------------- letters

    def written(self, campaign_id: int, giver_id: str) -> list[Kudos]:
        """The letters a member wrote in a campaign, the latest first.

        Args:
            campaign_id: The campaign.
            giver_id: The member.

        Returns:
            The letters.
        """
        return self.letters.written(campaign_id, giver_id)

    def remaining(self, campaign: GratitudeCampaign, giver_id: str) -> int | None:
        """How many more letters a member may write in a campaign.

        Args:
            campaign: The campaign.
            giver_id: The member.

        Returns:
            The count, or None without a limit.
        """
        if campaign.max_letters is None:
            return None
        return max(campaign.max_letters - self.letters.count_written(campaign.id, giver_id), 0)

    def received(self, receiver_id: str, viewer_id: str, can_moderate: bool) -> list[Kudos]:
        """The letters delivered to a member: theirs to read, or a moderator's.

        Args:
            receiver_id: The member.
            viewer_id: Who reads them.
            can_moderate: Whether the viewer holds ``moderation.manage``.

        Returns:
            The letters, the latest campaign first.

        Raises:
            NotFoundError: If the member does not exist.
            UnauthorizedError: If the viewer is someone else (``KUDOS_PRIVATE``).
        """
        self.users.get_by_id_or_404(receiver_id)
        if viewer_id != receiver_id and not can_moderate:
            raise UnauthorizedError(
                "A member's letters are theirs to read.", code="KUDOS_PRIVATE", action="kudos"
            )
        return self.letters.received(receiver_id)

    def write(self, campaign_id: int, giver_id: str, draft: LetterDraft) -> Kudos:
        """Write a member a letter in an open campaign.

        Args:
            campaign_id: The campaign.
            giver_id: Who writes it.
            draft: For whom, the text, whether anonymously.

        Returns:
            The letter.

        Raises:
            NotFoundError: If the campaign or the member does not exist.
            ValidationError: Campaign not open (``CAMPAIGN_NOT_OPEN``), oneself
                or a former member (``INVALID_RECEIVER``), anonymity not allowed
                (``ANONYMOUS_NOT_ALLOWED``), the limit reached
                (``LETTER_LIMIT_REACHED``), the message empty or too long.
            DuplicateLetterError: If the giver already wrote to them.
            RateLimitedError: If the giver wrote too often.
        """
        campaign = self.get(campaign_id)
        if campaign_status(campaign, now_utc()) != GRATITUDE_OPEN:
            raise _closed()
        self._check_receiver(giver_id, draft.receiver_id)
        message = _clean_message(draft.message)
        self._check_anonymous(campaign, draft.anonymous)
        if self.letters.find(campaign.id, giver_id, draft.receiver_id):
            raise DuplicateLetterError("You already wrote to this member.")
        if self.remaining(campaign, giver_id) == 0:
            raise ValidationError(
                "You wrote every letter this campaign allows.",
                code="LETTER_LIMIT_REACHED",
                details={"limit": campaign.max_letters},
            )
        self.rate_limits.hit(KUDOS_LIMIT, giver_id)
        letter = Kudos(
            giver_id=giver_id,
            receiver_id=draft.receiver_id,
            campaign_id=campaign.id,
            message=message,
            anonymous=draft.anonymous,
        )
        try:
            self.letters.add(letter)
            db.session.commit()
        except IntegrityError as error:
            db.session.rollback()
            if getattr(error.orig.diag, "constraint_name", None) != LETTER_UNIQUE_CONSTRAINT:
                raise
            raise DuplicateLetterError("You already wrote to this member.") from error
        logger.info("Gratitude letter %s written in campaign %s", letter.id, campaign.id)
        return letter

    def rewrite(
        self, letter_id: int, giver_id: str, message: str | None, anonymous: bool
    ) -> Kudos:
        """Rewrite a letter one wrote while its campaign is open (moderated again).

        The text it replaces goes to the application log, for moderation.

        Args:
            letter_id: The letter.
            giver_id: Who asks: only its writer may.
            message: The new text.
            anonymous: Whether it hides its writer.

        Returns:
            The letter.

        Raises:
            NotFoundError: If it does not exist or is someone else's.
            ValidationError: Campaign not open, anonymity not allowed, the
                message empty or too long.
            RateLimitedError: If the giver wrote too often.
        """
        letter = self._own(letter_id, giver_id)
        if campaign_status(letter.campaign, now_utc()) != GRATITUDE_OPEN:
            raise _closed()
        cleaned = _clean_message(message)
        self._check_anonymous(letter.campaign, anonymous)
        if (cleaned, anonymous) == (letter.message, letter.anonymous):
            return letter
        self.rate_limits.hit(KUDOS_LIMIT, giver_id)
        previous = letter.message
        letter.message, letter.anonymous = cleaned, anonymous
        letter.approved_at = letter.rejected_at = None
        db.session.commit()
        logger.info(
            "Gratitude letter %s rewritten by its writer; it read: %r", letter_id, previous
        )
        return letter

    def withdraw(self, letter_id: int, giver_id: str) -> None:
        """Withdraw a letter one wrote, delivered or not (as a kudos).

        Its text goes to the application log, for moderation.

        Args:
            letter_id: The letter.
            giver_id: Who asks: only its writer may.

        Raises:
            NotFoundError: If it does not exist or is someone else's.
        """
        letter = self._own(letter_id, giver_id)
        message = letter.message
        self.letters.delete(letter)
        db.session.commit()
        logger.info("Gratitude letter %s withdrawn by its writer; it read: %r", letter_id, message)

    # -------------------------------------------------------------- moderation

    def letters_of(
        self, campaign_id: int, status: str | None, page: int, per_page: int
    ) -> Pagination:
        """A campaign's letters for the admins, the oldest first.

        Args:
            campaign_id: The campaign.
            status: Only those of that status (``LETTER_STATUSES``; None: all).
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of letters.

        Raises:
            NotFoundError: If the campaign does not exist.
            ValidationError: If the status is unknown (``INVALID_STATUS``).
        """
        self.get(campaign_id, can_manage=True)
        if status and status not in LETTER_STATUSES:
            raise ValidationError(
                "Unknown status.",
                field="status",
                code="INVALID_STATUS",
                details={"allowed": LETTER_STATUSES},
            )
        return self.letters.of_campaign(campaign_id, status, page, per_page)

    def moderate(self, letter_id: int, actor_id: str, *, approve: bool) -> Kudos:
        """Approve or reject a letter of a moderated campaign.

        Approved after the delivery, it reaches its receiver at once; rejected
        after it, it is taken back from them.

        Args:
            letter_id: The letter.
            actor_id: The admin, for the log.
            approve: True to approve it, False to reject it.

        Returns:
            The letter.

        Raises:
            NotFoundError: If it does not exist.
            ValidationError: If its campaign is not moderated (``NOT_MODERATED``).
        """
        letter = self.letters.get_letter(letter_id)
        if letter is None:
            raise _letter_not_found(letter_id)
        if not letter.campaign.moderated:
            raise ValidationError("This campaign is not moderated.", code="NOT_MODERATED")
        now = now_utc()
        letter.approved_at, letter.rejected_at = (now, None) if approve else (None, now)
        db.session.commit()
        logger.info(
            "Gratitude letter %s %s by %s",
            letter_id,
            "approved" if approve else "rejected",
            actor_id,
        )
        return letter

    def approve_pending(self, campaign_id: int, actor_id: str) -> int:
        """Approve every letter of a campaign still waiting.

        Args:
            campaign_id: The campaign.
            actor_id: The admin, for the log.

        Returns:
            How many were approved.

        Raises:
            NotFoundError: If the campaign does not exist.
        """
        self.get(campaign_id, can_manage=True)
        pending = self.letters.pending(campaign_id)
        now = now_utc()
        for letter in pending:
            letter.approved_at = now
        db.session.commit()
        logger.info(
            "%s gratitude letter(s) of campaign %s approved by %s",
            len(pending),
            campaign_id,
            actor_id,
        )
        return len(pending)

    # ---------------------------------------------------------------- delivery

    def deliver(self, campaign_id: int, actor_id: str | None) -> GratitudeCampaign:
        """Deliver a campaign's letters now (writing must be closed).

        Args:
            campaign_id: The campaign.
            actor_id: The admin, or None for the scheduler.

        Returns:
            The campaign.

        Raises:
            NotFoundError: If it does not exist.
            ValidationError: If writing is still open or it was delivered
                (``CAMPAIGN_NOT_CLOSED``).
        """
        campaign = self.get(campaign_id, can_manage=True)
        if campaign_status(campaign, now_utc()) != GRATITUDE_CLOSED:
            raise ValidationError(
                "Letters are delivered once writing closed, and once.",
                code="CAMPAIGN_NOT_CLOSED",
            )
        self._deliver(campaign, actor_id)
        return campaign

    def deliver_due(self) -> int:
        """Deliver the campaigns whose delivery time has come (the scheduler).

        Returns:
            How many campaigns were delivered.
        """
        due = self.campaigns.due_for_delivery(now_utc())
        for campaign in due:
            self._deliver(campaign, None)
        return len(due)

    # ---------------------------------------------------------------- helpers

    def _deliver(self, campaign: GratitudeCampaign, actor_id: str | None) -> None:
        campaign.delivered_at = now_utc()
        self.outbox.enqueue(GRATITUDE_DELIVERY_TASK, {"campaign_id": campaign.id})
        db.session.commit()
        logger.info(
            "Gratitude campaign %s delivered by %s", campaign.id, actor_id or "the scheduler"
        )

    def _own(self, letter_id: int, giver_id: str) -> Kudos:
        letter = self.letters.get_letter(letter_id)
        if letter is None or letter.giver_id != giver_id:
            raise _letter_not_found(letter_id)
        return letter

    def _check_receiver(self, giver_id: str, receiver_id: str) -> None:
        receiver = self.users.get_by_id_or_404(receiver_id)
        if (
            receiver_id == giver_id
            or receiver_id == FORMER_MEMBER_ID
            or receiver.not_player_as_of is not None
        ):
            raise ValidationError(
                "Letters go to another member of the club.",
                field="receiver_id",
                code="INVALID_RECEIVER",
            )

    @staticmethod
    def _check_anonymous(campaign: GratitudeCampaign, anonymous: bool) -> None:
        if anonymous and not campaign.allow_anonymous:
            raise ValidationError(
                "This campaign's letters are signed.",
                field="anonymous",
                code="ANONYMOUS_NOT_ALLOWED",
            )

    def _check_name_free(self, name: str | None, campaign_id: int | None) -> None:
        if name is None:
            return
        existing = self.campaigns.get_by_name(name)
        if existing is not None and existing.id != campaign_id:
            raise ValidationError("Campaign name already exists.", field="name", code="NAME_TAKEN")
