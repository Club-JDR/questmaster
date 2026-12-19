"""Tests for GratitudeService: campaigns of letters members write each other."""

import logging
from datetime import timedelta
from unittest.mock import patch

import pytest

from config.constants import (
    GRATITUDE_CLOSED,
    GRATITUDE_DELIVERED,
    GRATITUDE_OPEN,
    GRATITUDE_UPCOMING,
    LETTER_APPROVED,
    LETTER_PENDING,
    LETTER_REJECTED,
)
from core.exceptions import (
    DuplicateLetterError,
    NotFoundError,
    ResourceInUseError,
    UnauthorizedError,
    ValidationError,
)
from core.models import Todo
from core.services.discord_outbox import DiscordOutboxService
from core.services.gratitude import GratitudeService, LetterDraft, campaign_status, is_delivered
from core.services.kudos import KudosService
from core.utils.timezone import now_utc
from tests.factories import UserFactory


@pytest.fixture
def service(db_session, mock_discord):
    return GratitudeService(outbox=DiscordOutboxService(discord_service=mock_discord))


@pytest.fixture
def people(db_session):
    """Three members."""
    return (
        UserFactory(db_session, name="Alice"),
        UserFactory(db_session, name="Bob"),
        UserFactory(db_session, name="Chloé"),
    )


def _campaign(service, name="Lettres de gratitude 2027", *, opened=-1, closes=10, **fields):
    """A campaign opened ``opened`` days from now, closing ``closes`` days from now."""
    now = now_utc()
    data = {
        "name": name,
        "opens_at": now + timedelta(days=opened),
        "closes_at": now + timedelta(days=closes),
        "delivers_at": now + timedelta(days=closes + 2),
        **fields,
    }
    return service.create(data, "admin")


def _close(campaign, db_session):
    """Writing closed an hour ago, delivery in a day."""
    campaign.closes_at = now_utc() - timedelta(hours=1)
    campaign.delivers_at = now_utc() + timedelta(days=1)
    db_session.flush()


def _write(service, campaign, giver, receiver, message="Merci pour tout !", anonymous=False):
    return service.write(campaign.id, giver.id, LetterDraft(receiver.id, message, anonymous))


class TestCampaigns:
    def test_created_with_its_settings_and_trimmed_name(self, service):
        campaign = _campaign(service, "  Saint-Valentin  ", max_letters=1, allow_anonymous=False)

        assert campaign.name == "Saint-Valentin"
        assert (campaign.max_letters, campaign.allow_anonymous, campaign.moderated) == (
            1,
            False,
            True,
        )
        assert campaign_status(campaign, now_utc()) == GRATITUDE_OPEN

    def test_refuses_a_taken_name_dates_out_of_order_and_no_letter(self, service):
        _campaign(service, "Noël")
        with pytest.raises(ValidationError) as taken:
            _campaign(service, "Noël")
        assert taken.value.code == "NAME_TAKEN"

        now = now_utc()
        with pytest.raises(ValidationError) as order:
            service.create(
                {"name": "x", "opens_at": now, "closes_at": now, "delivers_at": now}, "admin"
            )
        assert order.value.code == "INVALID_PERIOD"
        with pytest.raises(ValidationError) as early:
            service.create(
                {
                    "name": "y",
                    "opens_at": now,
                    "closes_at": now + timedelta(days=2),
                    "delivers_at": now + timedelta(days=1),
                },
                "admin",
            )
        assert early.value.field == "delivers_at"
        with pytest.raises(ValidationError) as limit:
            _campaign(service, "z", max_letters=0)
        assert limit.value.code == "INVALID_LIMIT"

    def test_an_upcoming_campaign_is_the_managers_only(self, service):
        campaign = _campaign(service, opened=3, closes=10)

        assert campaign_status(campaign, now_utc()) == GRATITUDE_UPCOMING
        with pytest.raises(NotFoundError):
            service.get(campaign.id)
        assert service.get(campaign.id, can_manage=True) is campaign
        assert campaign not in service.listed(can_manage=False)
        assert campaign in service.listed(can_manage=True)
        assert campaign not in service.open_now()

    def test_a_campaign_with_letters_is_not_deleted(self, service, people):
        alice, bob, _ = people
        empty = _campaign(service, "Vide")
        used = _campaign(service, "Utilisée")
        _write(service, used, alice, bob)

        service.delete(empty.id, "admin")
        with pytest.raises(ResourceInUseError):
            service.delete(used.id, "admin")

    def test_moderation_stays_once_delivered(self, service, db_session):
        campaign = _campaign(service)
        _close(campaign, db_session)
        service.deliver(campaign.id, "admin")

        with pytest.raises(ValidationError) as refused:
            service.update(campaign.id, {"moderated": False}, "admin")
        assert refused.value.code == "CAMPAIGN_DELIVERED"
        assert service.update(campaign.id, {"emoji": "🎄"}, "admin").emoji == "🎄"


class TestWrite:
    def test_writes_a_trimmed_anonymous_letter(self, service, people):
        alice, bob, _ = people
        campaign = _campaign(service)

        letter = _write(service, campaign, alice, bob, "  Merci !  ", anonymous=True)

        assert (letter.giver_id, letter.receiver_id, letter.campaign_id) == (
            alice.id,
            bob.id,
            campaign.id,
        )
        assert (letter.message, letter.anonymous, letter.game_id) == ("Merci !", True, None)
        assert [l.id for l in service.written(campaign.id, alice.id)] == [letter.id]

    def test_refuses_oneself_former_members_an_empty_text_and_a_second_letter(
        self, service, people, db_session
    ):
        alice, bob, _ = people
        former = UserFactory(db_session, not_player_as_of=now_utc())
        campaign = _campaign(service)

        for receiver in (alice, former):
            with pytest.raises(ValidationError) as wrong:
                _write(service, campaign, alice, receiver)
            assert wrong.value.code == "INVALID_RECEIVER"
        with pytest.raises(ValidationError) as empty:
            _write(service, campaign, alice, bob, "   ")
        assert empty.value.code == "MESSAGE_REQUIRED"
        _write(service, campaign, alice, bob)
        with pytest.raises(DuplicateLetterError):
            _write(service, campaign, alice, bob)

    def test_a_second_letter_racing_the_first_is_a_duplicate_not_a_crash(self, service, people):
        """Both pass the duplicate check; the unique constraint refuses the second."""
        alice, bob, chloe = people
        campaign = _campaign(service)
        _write(service, campaign, alice, bob)

        with (
            patch.object(service.letters, "find", return_value=None),
            pytest.raises(DuplicateLetterError),
        ):
            _write(service, campaign, alice, bob, "Encore merci")

        assert [l.message for l in service.written(campaign.id, alice.id)] == ["Merci pour tout !"]
        assert _write(service, campaign, alice, chloe).id

    def test_one_letter_for_a_valentine_and_signed_when_asked(self, service, people):
        alice, bob, chloe = people
        valentine = _campaign(service, "Saint-Valentin", max_letters=1, allow_anonymous=False)

        with pytest.raises(ValidationError) as signed:
            _write(service, valentine, alice, bob, anonymous=True)
        assert signed.value.code == "ANONYMOUS_NOT_ALLOWED"
        assert service.remaining(valentine, alice.id) == 1
        _write(service, valentine, alice, bob)
        assert service.remaining(valentine, alice.id) == 0
        with pytest.raises(ValidationError) as limit:
            _write(service, valentine, alice, chloe)
        assert limit.value.code == "LETTER_LIMIT_REACHED"

    def test_only_while_the_campaign_is_open(self, service, people, db_session):
        alice, bob, chloe = people
        campaign = _campaign(service)
        letter = _write(service, campaign, alice, bob)
        _close(campaign, db_session)

        with pytest.raises(ValidationError) as closed:
            _write(service, campaign, alice, chloe)
        assert closed.value.code == "CAMPAIGN_NOT_OPEN"
        with pytest.raises(ValidationError):
            service.rewrite(letter.id, alice.id, "Autre chose", False)

    def test_a_rewrite_goes_back_to_moderation_and_is_logged(self, service, people, caplog):
        alice, bob, _ = people
        campaign = _campaign(service)
        letter = _write(service, campaign, alice, bob, "Premier jet")
        service.moderate(letter.id, "admin", approve=True)

        with caplog.at_level(logging.INFO, logger="core.services.gratitude"):
            service.rewrite(letter.id, alice.id, "Second jet", True)

        assert (letter.message, letter.anonymous, letter.approved_at) == ("Second jet", True, None)
        assert "Premier jet" in caplog.text

    def test_only_its_writer_rewrites_or_withdraws_it(self, service, people):
        alice, bob, _ = people
        campaign = _campaign(service)
        letter = _write(service, campaign, alice, bob)

        with pytest.raises(NotFoundError):
            service.rewrite(letter.id, bob.id, "Hop", False)
        with pytest.raises(NotFoundError):
            service.withdraw(letter.id, bob.id)
        service.withdraw(letter.id, alice.id)
        assert service.written(campaign.id, alice.id) == []

    def test_kudos_endpoints_do_not_rewrite_a_letter(self, service, people):
        alice, bob, _ = people
        letter = _write(service, _campaign(service), alice, bob)

        with pytest.raises(NotFoundError):
            KudosService().update(letter.id, alice.id, "Hop")


class TestModerationAndDelivery:
    def test_only_approved_letters_reach_their_receiver(
        self, service, people, db_session, mock_discord, test_app, monkeypatch
    ):
        monkeypatch.setitem(test_app.config, "MEMBERS_CHANNEL_ID", "555")
        alice, bob, chloe = people
        campaign = _campaign(service, emoji="🎄")
        approved = _write(service, campaign, alice, bob)
        rejected = _write(service, campaign, chloe, bob)
        pending = _write(service, campaign, bob, alice)
        service.moderate(approved.id, "admin", approve=True)
        service.moderate(rejected.id, "admin", approve=False)
        assert service.counts(campaign.id) == {
            LETTER_PENDING: 1,
            LETTER_APPROVED: 1,
            LETTER_REJECTED: 1,
        }
        assert [l.id for l in service.letters_of(campaign.id, "pending", 1, 20).items] == [
            pending.id
        ]
        assert not is_delivered(approved)

        _close(campaign, db_session)
        service.deliver(campaign.id, "admin")
        service.outbox.drain()

        assert campaign_status(campaign, now_utc()) == GRATITUDE_DELIVERED
        assert [l.id for l in service.received(bob.id, bob.id, False)] == [approved.id]
        assert service.received(alice.id, alice.id, False) == []
        content, channel = mock_discord.send_message.call_args.args
        assert channel == "555"
        assert (
            "🎄 **Lettres de gratitude 2027**" in content and "1 lettre pour 1 membre" in content
        )

        # Approved after the delivery, a letter reaches its receiver at once.
        service.moderate(pending.id, "admin", approve=True)
        assert [l.id for l in service.received(alice.id, alice.id, False)] == [pending.id]

    def test_delivered_letters_are_toasts_and_reportable_not_before(
        self, service, people, db_session
    ):
        alice, bob, _ = people
        kudos = KudosService()
        campaign = _campaign(service, moderated=False)
        letter = _write(service, campaign, alice, bob, anonymous=True)

        assert kudos.count_unseen(bob.id) == 0
        with pytest.raises(NotFoundError):
            kudos.mark_seen(letter.id, bob.id)

        _close(campaign, db_session)
        assert service.deliver_due() == 0
        campaign.delivers_at = now_utc() - timedelta(minutes=1)
        assert service.deliver_due() == 1

        assert [k.id for k in kudos.unseen(bob.id)] == [letter.id]
        assert kudos.count(bob.id) == 0  # Letters are no thumbs-up.
        kudos.report(letter.id, bob.id, None)
        assert letter.hidden_at is not None
        todo = db_session.query(Todo).filter_by(source="report", created_by_id=bob.id).one()
        assert todo.title == "Signalement d'une lettre de gratitude"
        assert f"Personne concernée : {alice.name}" in todo.body  # Even anonymous.

    def test_delivered_once_and_only_once_writing_closed(self, service, db_session):
        campaign = _campaign(service)
        with pytest.raises(ValidationError) as still_open:
            service.deliver(campaign.id, "admin")
        assert still_open.value.code == "CAMPAIGN_NOT_CLOSED"

        _close(campaign, db_session)
        assert campaign_status(campaign, now_utc()) == GRATITUDE_CLOSED
        service.deliver(campaign.id, "admin")
        with pytest.raises(ValidationError):
            service.deliver(campaign.id, "admin")

    def test_approves_every_pending_letter_and_only_those(self, service, people, caplog):
        alice, bob, chloe = people
        campaign = _campaign(service)
        other = _campaign(service, "Saint-Valentin")
        first = _write(service, campaign, alice, bob)
        second = _write(service, campaign, bob, chloe)
        rejected = _write(service, campaign, chloe, alice)
        elsewhere = _write(service, other, alice, bob)
        service.moderate(rejected.id, "admin", approve=False)

        with caplog.at_level(logging.INFO):
            assert service.approve_pending(campaign.id, "42") == 2

        assert service.counts(campaign.id) == {
            LETTER_PENDING: 0,
            LETTER_APPROVED: 2,
            LETTER_REJECTED: 1,
        }
        assert first.approved_at is not None
        assert second.approved_at is not None
        assert rejected.approved_at is None
        assert service.counts(other.id)[LETTER_PENDING] == 1
        assert elsewhere.approved_at is None
        assert "approved by 42" in caplog.text
        assert service.approve_pending(campaign.id, "42") == 0

    def test_approving_all_needs_an_existing_campaign(self, service):
        with pytest.raises(NotFoundError):
            service.approve_pending(424242, "42")

    def test_a_campaign_without_moderation_counts_its_letters_approved(self, service, people):
        alice, bob, _ = people
        campaign = _campaign(service, moderated=False)
        _write(service, campaign, alice, bob)

        assert service.counts(campaign.id)[LETTER_APPROVED] == 1
        with pytest.raises(ValidationError) as refused:
            service.moderate(service.written(campaign.id, alice.id)[0].id, "admin", approve=True)
        assert refused.value.code == "NOT_MODERATED"

    def test_received_letters_are_private(self, service, people):
        alice, bob, _ = people
        with pytest.raises(UnauthorizedError):
            service.received(bob.id, alice.id, False)
        assert service.received(bob.id, alice.id, True) == []
