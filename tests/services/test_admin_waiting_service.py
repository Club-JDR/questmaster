"""Tests for AdminWaitingService: what waits for an admin, by the sections they may open."""

from dataclasses import asdict
from datetime import date, timedelta

import pytest

from core.models import (
    Decision,
    DecisionVote,
    DiscordTask,
    GratitudeCampaign,
    Kudos,
    Project,
    ProjectKind,
    ProjectValidation,
    ProjectValidationAnswer,
    Todo,
)
from core.services.admin_waiting import AdminWaiting, AdminWaitingService
from core.utils.timezone import now_utc
from tests.factories import InfractionFactory, UserFactory


@pytest.fixture
def service(db_session):
    return AdminWaitingService()


def _user(db_session, *, admin=False, permissions=()):
    user = UserFactory(db_session)
    user.is_admin = admin
    user.permissions = set(permissions)
    return user


def _decision(db_session, *, ends_in=3, closed=False, voters=()):
    decision = Decision(
        subject="Convention",
        detail="On y va.",
        ends_at=now_utc() + timedelta(days=ends_in),
        closed_at=now_utc() if closed else None,
        majority="two_thirds",
        closes_early=True,
        votes=[DecisionVote(user_id=voter, choice="for") for voter in voters],
    )
    db_session.add(decision)


def _letters(db_session, *, moderated=True, delivered=False, approved=0, pending=0):
    now = now_utc()
    campaign = GratitudeCampaign(
        name=f"Lettres {now.timestamp()} {moderated} {delivered}",
        opens_at=now - timedelta(days=5),
        closes_at=now + timedelta(days=5),
        delivers_at=now + timedelta(days=6),
        moderated=moderated,
        delivered_at=now if delivered else None,
    )
    db_session.add(campaign)
    db_session.flush()
    for index in range(approved + pending):
        db_session.add(
            Kudos(
                campaign_id=campaign.id,
                giver_id=UserFactory(db_session).id,
                receiver_id=UserFactory(db_session).id,
                message="Merci !",
                approved_at=now if index < approved else None,
            )
        )


def test_a_member_without_any_section_sees_nothing(db_session, service):
    assert service.waiting(_user(db_session)) == AdminWaiting()


def test_each_count_follows_its_section(db_session, service):
    moderator = _user(db_session, permissions={"moderation.manage"})
    waiting = asdict(service.waiting(moderator))
    assert {key for key, value in waiting.items() if value is not None} == {"infractions_recent"}

    admin = _user(db_session, admin=True)
    assert None not in asdict(service.waiting(admin)).values()


def test_counts_my_open_tasks_and_the_unassigned_ones(db_session, service):
    admin, other = _user(db_session, admin=True), UserFactory(db_session)
    before = service.waiting(admin)
    db_session.add_all(
        [
            Todo(title="à moi", assignee_id=admin.id),
            Todo(title="à moi, finie", assignee_id=admin.id, done_at=now_utc()),
            Todo(title="à personne"),
            Todo(title="à quelqu'un d'autre", assignee_id=other.id),
        ]
    )
    db_session.flush()

    after = service.waiting(admin)

    assert after.todos_mine - before.todos_mine == 1
    assert after.todos_unassigned - before.todos_unassigned == 1


def test_counts_the_open_decisions_i_have_not_voted_on(db_session, service):
    admin = _user(db_session, admin=True)
    db_session.query(Decision).delete()
    _decision(db_session)
    _decision(db_session, voters=[admin.id])
    _decision(db_session, voters=[UserFactory(db_session).id])
    _decision(db_session, closed=True)
    _decision(db_session, ends_in=-1)
    db_session.flush()

    assert service.waiting(admin).decisions_to_vote == 2


def test_counts_the_open_projects_whose_validation_i_have_not_answered(db_session, service):
    admin = _user(db_session, admin=True)
    db_session.query(Project).delete()

    def project(status="active", answered=False, closed=False):
        validation = ProjectValidation(
            recap="Ok ?", due_on=date(2027, 1, 1), closed_at=now_utc() if closed else None
        )
        if answered:
            validation.answers.append(ProjectValidationAnswer(user_id=admin.id, choice="agree"))
        made = Project(title="P", kind=ProjectKind(name=f"K{id(validation)}"), status=status)
        made.validations.append(validation)
        db_session.add(made)

    project()
    project(status="paused")
    project(answered=True)
    project(closed=True)
    project(status="done")
    db_session.flush()

    assert service.waiting(admin).projects_to_answer == 2


def test_counts_the_letters_waiting_in_moderated_campaigns_not_delivered(db_session, service):
    manager = _user(db_session, permissions={"gratitude.manage"})
    before = service.waiting(manager).letters_to_moderate
    _letters(db_session, approved=1, pending=2)
    _letters(db_session, moderated=False, pending=3)
    _letters(db_session, delivered=True, pending=4)
    db_session.flush()

    assert service.waiting(manager).letters_to_moderate - before == 2


def test_counts_the_failed_discord_tasks(db_session, service):
    operator = _user(db_session, permissions={"discord_task.manage"})
    before = service.waiting(operator).discord_tasks_failed
    db_session.add_all(
        [
            DiscordTask(task_type="send_message", payload={}, status="failed"),
            DiscordTask(task_type="send_message", payload={}, status="pending"),
        ]
    )
    db_session.flush()

    assert service.waiting(operator).discord_tasks_failed - before == 1


def test_counts_the_infractions_of_the_last_week(db_session, service):
    moderator = _user(db_session, permissions={"moderation.manage"})
    before = service.waiting(moderator).infractions_recent
    InfractionFactory(db_session)
    InfractionFactory(db_session, created_at=now_utc() - timedelta(days=8))

    assert service.waiting(moderator).infractions_recent - before == 1
