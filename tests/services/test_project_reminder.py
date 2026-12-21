"""Tests for ProjectReminderService and its outbox task: milestones near or past their day,
idle posts, written in each project's post at the hour the admins set."""

from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from core.exceptions import DiscordAPIError
from core.models import (
    DiscordTask,
    Project,
    ProjectInterest,
    ProjectKind,
    ProjectMilestone,
    ProjectValidation,
    ProjectValidationAnswer,
)
from core.services.discord_outbox import DiscordOutboxService
from core.services.project_reminder import ProjectReminderService
from core.services.setting import SettingsService
from tests.factories import UserFactory

POST = "910000000000000123"
ROLE = "910000000000000777"
# 10:00 in Paris, in winter.
NOW = datetime(2027, 1, 10, 9, 0, tzinfo=timezone.utc)
TODAY = date(2027, 1, 10)


def human(days_ago: int) -> dict:
    stamp = (NOW - timedelta(days=days_ago)).isoformat()
    return {"author": {"id": "1", "bot": False}, "timestamp": stamp}


BOT = {"author": {"id": "2", "bot": True}, "timestamp": NOW.isoformat()}


@pytest.fixture
def settings():
    values = {"DISCORD_ADMIN_ROLE_ID": ROLE}
    with patch("core.services.setting.SettingsService.get", lambda self, key: values.get(key)):
        yield values


@pytest.fixture
def service(db_session, mock_discord, settings):
    db_session.query(DiscordTask).filter_by(status="pending").delete()
    db_session.query(Project).delete()
    db_session.query(ProjectKind).delete()
    mock_discord.list_messages.return_value = [BOT, human(1)]
    mock_discord.create_message.return_value = {"id": "msg"}
    return ProjectReminderService(
        outbox=DiscordOutboxService(discord_service=mock_discord), discord=mock_discord
    )


@pytest.fixture
def ada(db_session):
    return UserFactory(db_session, name="Ada")


@pytest.fixture
def project(db_session, service):
    made = Project(
        title="Convention",
        kind=ProjectKind(name="Événement"),
        status="active",
        post_id=POST,
        created_at=NOW - timedelta(days=60),
    )
    db_session.add(made)
    db_session.flush()
    return made


def add(project, db_session, due_on, **fields):
    milestone = ProjectMilestone(title="Salle", due_on=due_on, **fields)
    project.milestones.append(milestone)
    db_session.flush()
    return milestone


def sent(mock_discord):
    return [call.kwargs for call in mock_discord.create_message.call_args_list]


def test_a_milestone_is_recalled_two_days_before_calling_its_own_lead(
    service, project, db_session, mock_discord, ada
):
    project.lead_id = UserFactory(db_session, name="Bob").id
    add(project, db_session, TODAY + timedelta(days=2), lead_id=ada.id)

    assert service.remind(NOW) == 1
    assert service.remind(NOW) == 0  # once
    service.outbox.drain()

    (message,) = sent(mock_discord)
    assert message["content"].startswith(f"<@{ada.id}> ⏰ Jalon « Salle » pour le <t:")
    assert message["allowed_mentions"] == {"users": [ada.id]}
    assert project.logs[-1].action == "reminded_soon"


def test_a_passed_milestone_is_recalled_once_then_left(service, project, db_session, mock_discord):
    bob = UserFactory(db_session, name="Bob").id
    project.interests.append(ProjectInterest(user_id=bob))
    add(project, db_session, TODAY - timedelta(days=1))

    assert service.remind(NOW) == 1
    assert service.remind(NOW + timedelta(days=1)) == 0
    service.outbox.drain()

    assert "dépassé" in sent(mock_discord)[0]["content"]
    assert sent(mock_discord)[0]["allowed_mentions"] == {"users": [bob]}


def test_far_or_checked_milestones_are_left(service, project, db_session):
    add(project, db_session, TODAY + timedelta(days=3))
    add(project, db_session, TODAY, done_at=NOW)

    assert service.remind(NOW) == 0


def test_a_project_nobody_writes_in_calls_the_admin_role(
    service, project, db_session, mock_discord
):
    project.idle_days = 21
    mock_discord.list_messages.return_value = [BOT, human(22)]

    assert service.remind(NOW) == 1
    assert project.last_message_at == NOW - timedelta(days=22)
    assert service.remind(NOW + timedelta(days=5)) == 0  # not before another period
    assert service.remind(NOW + timedelta(days=21)) == 1
    service.outbox.drain()

    assert sent(mock_discord)[0]["content"].startswith(f"<@&{ROLE}> 💤 Plus aucun message ici")
    assert sent(mock_discord)[0]["allowed_mentions"] == {"roles": [ROLE]}


def test_a_message_since_the_reminder_starts_a_new_period(service, project, mock_discord):
    mock_discord.list_messages.return_value = [human(30)]
    assert service.remind(NOW) == 1

    mock_discord.list_messages.return_value = [human(-2)]  # two days after that reminder
    assert service.remind(NOW + timedelta(days=10)) == 0
    assert service.remind(NOW + timedelta(days=23)) == 1


def test_a_post_unread_keeps_what_was_known(service, project, mock_discord):
    project.last_message_at = NOW - timedelta(days=1)
    mock_discord.list_messages.side_effect = DiscordAPIError("down", status_code=500)

    assert service.remind(NOW) == 0
    assert project.last_message_at == NOW - timedelta(days=1)


def test_a_paused_project_gets_none_but_its_post_is_read(
    service, project, db_session, mock_discord
):
    project.status = "paused"
    add(project, db_session, TODAY)

    assert service.remind(NOW) == 0
    assert project.last_message_at == NOW - timedelta(days=1)


def test_a_reminder_no_longer_due_is_not_written(service, project, db_session, mock_discord):
    milestone = add(project, db_session, TODAY)
    service.remind(NOW)
    milestone.done_at = NOW

    service.outbox.drain()

    mock_discord.create_message.assert_not_called()


@pytest.mark.parametrize(("hour", "queued"), [(10, 1), (9, 0)])
def test_only_at_the_hour_the_admins_set(service, project, db_session, hour, queued):
    add(project, db_session, TODAY)
    with patch.object(SettingsService, "get_project_reminder_hour", return_value=hour):
        assert service.remind_if_due(NOW) == queued


def test_a_validation_is_recalled_the_day_before_to_those_who_did_not_answer(
    service, project, db_session, mock_discord
):
    ada, bob = (UserFactory(db_session, name=name) for name in ("Ada", "Bob"))
    ada.admin_seen = bob.admin_seen = True
    validation = ProjectValidation(recap="Ok ?", due_on=TODAY + timedelta(days=1))
    validation.answers.append(ProjectValidationAnswer(user_id=ada.id, choice="agree"))
    project.validations.append(validation)
    db_session.flush()

    assert service.remind(NOW) == 1
    assert service.remind(NOW) == 0  # once
    service.outbox.drain()

    message = sent(mock_discord)[0]
    assert "🗳️ Validation attendue pour le" in message["content"]
    called = message["allowed_mentions"]["users"]
    assert bob.id in called and ada.id not in called  # the dev database may hold other admins
