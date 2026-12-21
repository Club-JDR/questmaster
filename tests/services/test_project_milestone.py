"""Tests for ProjectMilestoneService: the milestones of an open project, and its log."""

from datetime import date

import pytest

from core.exceptions import NotFoundError, ProjectStateError, ValidationError
from core.models import DiscordTask, Project, ProjectKind
from core.services.discord_outbox import DiscordOutboxService
from core.services.project_milestone import MilestoneDraft, ProjectMilestoneService
from tests.factories import UserFactory

POST = "910000000000000123"


@pytest.fixture
def service(db_session, mock_discord):
    db_session.query(DiscordTask).filter_by(status="pending").delete()
    db_session.query(Project).delete()
    db_session.query(ProjectKind).delete()
    return ProjectMilestoneService(outbox=DiscordOutboxService(discord_service=mock_discord))


@pytest.fixture
def ada(db_session):
    user = UserFactory(db_session, name="Ada")
    user.admin_seen = True
    db_session.flush()
    return user


@pytest.fixture
def project(db_session, service, ada):
    kind = ProjectKind(name="Événement")
    made = Project(title="Convention", kind=kind, status="active", post_id=POST)
    db_session.add(made)
    db_session.flush()
    return made


def actions(project):
    return [(entry.action, entry.detail) for entry in project.logs]


def test_milestones_are_kept_by_day_with_their_own_lead(service, project, ada):
    service.add_milestone(project.id, ada.id, MilestoneDraft("Salle", date(2027, 3, 1)))
    service.add_milestone(project.id, ada.id, MilestoneDraft(" Devis ", date(2027, 2, 1), ada.id))

    assert [(m.title, m.lead_id) for m in project.milestones] == [
        ("Devis", ada.id),
        ("Salle", None),
    ]
    assert actions(project)[-1] == ("milestone_added", "Devis")
    assert service.outbox.drain() == 0  # the post shows no milestone: nothing to send


@pytest.mark.parametrize(
    ("draft", "field"),
    [
        (MilestoneDraft("  ", date(2027, 3, 1)), "title"),
        (MilestoneDraft("Salle", None), "due_on"),
        (MilestoneDraft("Salle", date(2027, 3, 1), "123"), "lead_id"),
    ],
)
def test_a_milestone_needs_a_title_a_day_and_an_admin_in_charge(
    service, project, ada, draft, field
):
    with pytest.raises(ValidationError) as refused:
        service.add_milestone(project.id, ada.id, draft)

    assert refused.value.details["field"] == field


def test_moving_its_day_lets_it_be_recalled_again(service, project, ada):
    service.add_milestone(project.id, ada.id, MilestoneDraft("Salle", date(2027, 3, 1)))
    milestone = project.milestones[0]
    milestone.soon_reminded = milestone.late_reminded = True

    service.update_milestone(project.id, milestone.id, ada.id, {"due_on": date(2027, 4, 1)})

    assert (milestone.soon_reminded, milestone.late_reminded) == (False, False)
    assert actions(project)[-1] == ("milestone_changed", "Salle")


def test_checked_then_unchecked(service, project, ada):
    service.add_milestone(project.id, ada.id, MilestoneDraft("Salle", date(2027, 3, 1)))
    milestone = project.milestones[0]

    service.update_milestone(project.id, milestone.id, ada.id, {"done": True})
    assert (milestone.done_by_id, milestone.done_at is not None) == (ada.id, True)
    service.update_milestone(project.id, milestone.id, ada.id, {"done": True})  # no change
    service.update_milestone(project.id, milestone.id, ada.id, {"done": False})

    assert milestone.done_at is None
    assert [a for a, _ in actions(project)][-2:] == ["milestone_done", "milestone_undone"]


def test_removed(service, project, ada):
    service.add_milestone(project.id, ada.id, MilestoneDraft("Salle", date(2027, 3, 1)))

    service.remove_milestone(project.id, project.milestones[0].id, ada.id)

    assert project.milestones == []
    assert actions(project)[-1] == ("milestone_removed", "Salle")
    with pytest.raises(NotFoundError):
        service.remove_milestone(project.id, 999_999, ada.id)


def test_an_ended_project_keeps_its_milestones_as_they_are(service, project, ada):
    project.status = "done"

    with pytest.raises(ProjectStateError) as refused:
        service.add_milestone(project.id, ada.id, MilestoneDraft("Salle", date(2027, 3, 1)))

    assert refused.value.code == "PROJECT_CLOSED"


def test_at_most_30(service, project, ada, monkeypatch):
    monkeypatch.setattr("core.services.project_milestone.PROJECT_MILESTONES_MAX", 1)
    service.add_milestone(project.id, ada.id, MilestoneDraft("Salle", date(2027, 3, 1)))

    with pytest.raises(ProjectStateError) as refused:
        service.add_milestone(project.id, ada.id, MilestoneDraft("Devis", date(2027, 3, 1)))

    assert (refused.value.code, refused.value.details) == (
        "PROJECT_TOO_MANY_MILESTONES",
        {"limit": 1},
    )
