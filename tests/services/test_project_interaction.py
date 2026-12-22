"""Tests for ProjectInteractionService: ``/projet`` and its forms."""

from unittest.mock import Mock

import pytest

from core.models import DiscordTask, Project, ProjectKind, User
from core.services.discord_outbox import DiscordOutboxService
from core.services.project import ProjectService
from core.services.project_interaction import (
    MSG_BAD_DAY,
    MSG_NO_FORUM,
    MSG_NO_KIND,
    MSG_NOT_ADMIN,
    MSG_REFUSED,
    ProjectInteractionService,
)
from tests.factories import UserFactory

FORUM, ADMIN_ROLE = "910000000000000001", "910000000000000002"
POST = "910000000000000123"
COMMAND, FORM = 2, 5
MESSAGE, MODAL = 4, 9


@pytest.fixture
def service(test_app, db_session, monkeypatch):
    monkeypatch.setitem(test_app.config, "PROJECTS_FORUM_ID", FORUM)
    monkeypatch.setitem(test_app.config, "DISCORD_ADMIN_ROLE_ID", ADMIN_ROLE)
    # A forum stored in the settings (the dev database's) would outrank the configuration.
    monkeypatch.setattr(
        ProjectService, "forum_id", staticmethod(lambda: test_app.config.get("PROJECTS_FORUM_ID"))
    )
    db_session.query(DiscordTask).delete()
    db_session.query(Project).delete()
    db_session.query(ProjectKind).delete()
    outbox = DiscordOutboxService(discord_service=Mock())
    return ProjectInteractionService(project_service=ProjectService(outbox=outbox))


@pytest.fixture
def kind(db_session):
    kind = ProjectKind(name="Événement")
    db_session.add(kind)
    db_session.flush()
    return kind


@pytest.fixture
def ada(db_session):
    return UserFactory(db_session, name="Ada").id


def _command(user_id, channel=None, roles=(ADMIN_ROLE,)):
    channel = channel or {"id": "910000000000000777", "type": 0}
    return {
        "type": COMMAND,
        "channel_id": channel["id"],
        "channel": channel,
        "member": {"user": {"id": user_id, "username": "ada"}, "roles": list(roles)},
        "data": {"name": "projet", "type": 1},
    }


def _form(user_id, custom_id, *, kind=None, lead=False, **texts):
    inputs = [{"type": 18, "component": {"custom_id": k, "value": v}} for k, v in texts.items()]
    if kind is not None:
        inputs.append({"type": 18, "component": {"custom_id": "kind", "values": [str(kind)]}})
    inputs.append(
        {"type": 18, "component": {"custom_id": "lead", "values": ["me"] if lead else []}}
    )
    return {
        "type": FORM,
        "member": {"user": {"id": user_id, "username": "ada"}, "roles": [ADMIN_ROLE]},
        "data": {"custom_id": custom_id, "components": inputs},
    }


def _fields(answer):
    return [row["component"]["custom_id"] for row in answer["data"]["components"]]


class TestCommand:
    def test_elsewhere_the_form_of_a_new_project(self, service, kind, ada):
        answer = service.handle(_command(ada))

        assert answer["type"] == MODAL
        assert answer["data"]["custom_id"] == "projet:new:0"
        assert _fields(answer) == ["title", "kind", "opening", "due", "lead"]
        options = answer["data"]["components"][1]["component"]["options"]
        assert options == [{"value": str(kind.id), "label": "Événement"}]

    def test_in_a_post_of_the_forum_the_form_bringing_it_in(self, service, kind, ada):
        channel = {"id": POST, "type": 11, "parent_id": FORUM, "name": "Convention"}

        answer = service.handle(_command(ada, channel))

        assert answer["data"]["custom_id"] == f"projet:import:{POST}"
        assert _fields(answer) == ["title", "kind", "due", "lead"]
        assert answer["data"]["components"][0]["component"]["value"] == "Convention"

    def test_a_post_already_followed(self, service, db_session, kind, ada):
        db_session.add(Project(title="Convention", kind_id=kind.id, post_id=POST))
        db_session.flush()
        channel = {"id": POST, "type": 11, "parent_id": FORUM, "name": "Convention"}

        answer = service.handle(_command(ada, channel))

        assert answer["type"] == MESSAGE
        assert "déjà [un projet suivi]" in answer["data"]["content"]

    def test_only_for_the_admins(self, service, kind, ada):
        answer = service.handle(_command(ada, roles=()))

        assert answer["data"]["content"] == MSG_NOT_ADMIN

    def test_not_without_a_forum(self, service, test_app, monkeypatch, kind, ada):
        monkeypatch.setitem(test_app.config, "PROJECTS_FORUM_ID", None)

        assert service.handle(_command(ada))["data"]["content"] == MSG_NO_FORUM

    def test_not_without_a_type(self, service, ada):
        assert service.handle(_command(ada))["data"]["content"] == MSG_NO_KIND


class TestForm:
    def test_a_new_project_led_by_who_sends_it(self, service, db_session, kind, ada):
        form = _form(
            ada,
            "projet:new:0",
            kind=kind.id,
            lead=True,
            title="Convention",
            opening="Un samedi.",
            due="12/04/2027",
        )

        answer = service.handle(form)

        project = db_session.query(Project).one()
        assert (project.title, project.lead_id, project.opening) == (
            "Convention",
            ada,
            "Un samedi.",
        )
        assert [(m.title, m.due_on.isoformat()) for m in project.milestones] == [
            ("Échéance", "2027-04-12")
        ]
        assert project.post_id is None
        assert "Le bot ouvre son post" in answer["data"]["content"]
        assert db_session.get(User, ada).admin_seen is True

    def test_a_post_brought_in(self, service, db_session, kind, ada):
        answer = service.handle(
            _form(ada, f"projet:import:{POST}", kind=kind.id, title="Convention")
        )

        project = db_session.query(Project).one()
        assert (project.post_id, project.lead_id) == (POST, None)
        assert "Ce post est suivi" in answer["data"]["content"]

    def test_brought_in_twice(self, service, db_session, kind, ada):
        service.handle(_form(ada, f"projet:import:{POST}", kind=kind.id, title="Convention"))

        answer = service.handle(_form(ada, f"projet:import:{POST}", kind=kind.id, title="Bis"))

        assert "déjà [un projet suivi]" in answer["data"]["content"]

    def test_a_bad_day(self, service, kind, ada):
        form = _form(ada, "projet:new:0", kind=kind.id, title="Convention", due="demain")

        assert service.handle(form)["data"]["content"] == MSG_BAD_DAY

    def test_no_title(self, service, kind, ada):
        form = _form(ada, "projet:new:0", kind=kind.id, title=" ")

        assert service.handle(form)["data"]["content"] == MSG_REFUSED
