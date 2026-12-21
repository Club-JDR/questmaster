"""Tests for ProjectValidationService, its message on Discord and its buttons."""

from datetime import date, timedelta
from unittest.mock import Mock, patch

import pytest

from core.exceptions import ProjectStateError, UnauthorizedError, ValidationError
from core.models import DiscordTask, Project, ProjectKind
from core.services.discord_outbox import DiscordOutboxService
from core.services.project_interaction import (
    MSG_VALIDATION_CLOSED,
    ProjectInteractionService,
)
from core.services.project_validation import ProjectValidationService, ValidationAnswer
from core.utils.project_message import answer_custom_id
from core.utils.timezone import now_utc, to_local
from tests.factories import UserFactory

POST, ROLE = "910000000000000123", "910000000000000777"
COMPONENT, UPDATE = 3, 7


def soon(days: int = 3) -> date:
    return to_local(now_utc()).date() + timedelta(days=days)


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
    mock_discord.create_message.return_value = {"id": "920000000000000001"}
    return ProjectValidationService(outbox=DiscordOutboxService(discord_service=mock_discord))


@pytest.fixture
def ada(db_session):
    return UserFactory(db_session, name="Ada")


@pytest.fixture
def bob(db_session):
    return UserFactory(db_session, name="Bob")


@pytest.fixture
def project(db_session, service):
    made = Project(title="Convention", kind=ProjectKind(name="Événement"), post_id=POST)
    db_session.add(made)
    db_session.flush()
    return made


def asked(service, project, ada):
    service.ask(project.id, ada.id, "Une journée le 12 avril, 8 tables.", soon())
    return project.validations[-1]


def test_asked_then_posted_calling_the_admins(service, project, ada, mock_discord):
    validation = asked(service, project, ada)
    service.outbox.drain()

    kwargs = mock_discord.create_message.call_args.kwargs
    assert mock_discord.create_message.call_args.args == (POST,)
    assert kwargs["content"] == f"<@&{ROLE}> Une validation vous attend."
    assert kwargs["allowed_mentions"] == {"parse": [], "roles": [ROLE]}
    assert "Une journée le 12 avril" in kwargs["embeds"][0]["description"]
    ids = [button["custom_id"] for button in kwargs["components"][0]["components"]]
    assert ids == [answer_custom_id(c, validation.id) for c in ("agree", "disagree", "no_opinion")]
    assert validation.message_id == "920000000000000001"
    assert project.logs[-1].action == "validation_asked"


def test_one_open_at_a_time(service, project, ada):
    first = asked(service, project, ada)

    with pytest.raises(ProjectStateError) as refused:
        asked(service, project, ada)

    assert (refused.value.code, refused.value.details) == (
        "PROJECT_VALIDATION_OPEN",
        {"id": first.id},
    )


@pytest.mark.parametrize(
    ("recap", "due_on", "field"),
    [(" ", soon(), "recap"), ("Ok ?", None, "due_on"), ("Ok ?", soon(-1), "due_on")],
)
def test_a_recap_and_a_day_to_come(service, project, ada, recap, due_on, field):
    with pytest.raises(ValidationError) as refused:
        service.ask(project.id, ada.id, recap, due_on)

    assert refused.value.details["field"] == field


def test_answers_change_while_open_the_comment_kept_by_a_button(service, project, ada):
    validation = asked(service, project, ada)

    service.answer(validation.id, ada.id, ValidationAnswer("disagree", " Trop tôt. "))
    service.answer(validation.id, ada.id, ValidationAnswer("agree", keep_comment=True))

    (answer,) = validation.answers
    assert (answer.choice, answer.comment) == ("agree", "Trop tôt.")
    service.answer(validation.id, ada.id, ValidationAnswer("agree"))
    assert answer.comment is None
    with pytest.raises(ValidationError):
        service.answer(validation.id, ada.id, ValidationAnswer("maybe"))


def test_closed_by_the_lead_alone_its_conclusion_written_in_the_post(
    service, project, ada, bob, mock_discord
):
    project.lead_id = ada.id
    validation = asked(service, project, ada)
    service.outbox.drain()

    with pytest.raises(UnauthorizedError) as refused:
        service.close(validation.id, bob.id, "Non.")
    assert refused.value.code == "PROJECT_NOT_LEAD"
    service.close(validation.id, ada.id, "Adopté : le 12 avril.")
    service.outbox.drain()

    assert validation.conclusion == "Adopté : le 12 avril."
    assert mock_discord.update_message.call_args.kwargs["components"] == []  # no more buttons
    line = mock_discord.create_message.call_args.kwargs["content"]
    assert line == f"🗳️ Validation close par <@{ada.id}>. Conclusion : Adopté : le 12 avril."
    with pytest.raises(ProjectStateError) as again:
        service.answer(validation.id, bob.id, ValidationAnswer("agree"))
    assert again.value.code == "PROJECT_VALIDATION_CLOSED"


def test_without_a_lead_any_admin_closes_it(service, project, ada, bob):
    validation = asked(service, project, ada)

    service.close(validation.id, bob.id, "Adopté.")

    assert validation.closed_by_id == bob.id
    with pytest.raises(ValidationError):
        service.ask(project.id, ada.id, "Encore ?", soon(-3))


def test_no_answer_once_the_project_ended(service, project, ada):
    validation = asked(service, project, ada)
    project.status = "dropped"

    with pytest.raises(ProjectStateError) as refused:
        service.answer(validation.id, ada.id, ValidationAnswer("agree"))

    assert refused.value.code == "PROJECT_CLOSED"


class TestButtons:
    @pytest.fixture
    def buttons(self, service):
        return ProjectInteractionService(
            project_service=Mock(), user_service=Mock(), validation_service=service
        )

    @staticmethod
    def click(user, custom_id):
        return {
            "type": COMPONENT,
            "data": {"custom_id": custom_id},
            "member": {"user": {"id": user.id, "username": user.name}, "roles": [ROLE]},
        }

    @pytest.fixture(autouse=True)
    def admin_role(self, test_app, monkeypatch):
        monkeypatch.setitem(test_app.config, "DISCORD_ADMIN_ROLE_ID", ROLE)

    def test_a_click_answers_and_shows_the_message_as_it_now_is(
        self, buttons, service, project, ada
    ):
        validation = asked(service, project, ada)
        buttons.users.get_or_create_from_interaction.return_value = ada

        with patch("core.services.project_interaction.interaction_actor_id", return_value=ada.id):
            answer = buttons.handle(self.click(ada, answer_custom_id("agree", validation.id)))

        assert answer["type"] == UPDATE
        assert "**D'accord (1)**" in answer["data"]["embeds"][0]["description"]
        assert validation.answers[0].user_id == ada.id

    def test_a_click_on_a_closed_one(self, buttons, service, project, ada):
        validation = asked(service, project, ada)
        service.close(validation.id, ada.id, "Fait.")

        with patch("core.services.project_interaction.interaction_actor_id", return_value=ada.id):
            answer = buttons.handle(self.click(ada, answer_custom_id("agree", validation.id)))

        assert answer["data"]["content"] == MSG_VALIDATION_CLOSED
