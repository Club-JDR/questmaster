"""Tests for ProjectValidationService (the requests for the admins' opinion), their messages on
Discord and their buttons."""

from datetime import date, timedelta
from unittest.mock import Mock, patch

import pytest

from core.exceptions import ProjectStateError, UnauthorizedError, ValidationError
from core.models import DiscordTask, Project, ProjectKind
from core.services.discord_outbox import DiscordOutboxService
from core.services.project_interaction import (
    MSG_NO_REASON,
    MSG_VALIDATION_CLOSED,
    ProjectInteractionService,
)
from core.services.project_validation import (
    ProjectValidationService,
    RequestDraft,
    ValidationAnswer,
    validated_frame,
)
from core.utils.project_message import answer_custom_id
from core.utils.timezone import now_utc, to_local
from tests.factories import UserFactory

POST, ROLE = "910000000000000123", "910000000000000777"
COMPONENT, MODAL_SUBMIT, MODAL, UPDATE = 3, 5, 9, 7


def soon(days: int = 3) -> date:
    return to_local(now_utc()).date() + timedelta(days=days)


@pytest.fixture
def settings():
    values = {"DISCORD_ADMIN_ROLE_ID": ROLE}
    with patch("core.services.setting.SettingsService.get", lambda self, key: values.get(key)):
        yield values


@pytest.fixture(autouse=True)
def vote_rules():
    rules = {"majority": "two_thirds", "min_votes": 3, "early": True}
    with (
        patch(
            "core.services.setting.SettingsService.get_decision_majority",
            lambda self: rules["majority"],
        ),
        patch(
            "core.services.setting.SettingsService.get_decision_min_votes",
            lambda self: rules["min_votes"],
        ),
        patch(
            "core.services.setting.SettingsService.is_decision_closed_early",
            lambda self: rules["early"],
        ),
    ):
        yield rules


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


def asked(service, project, ada, kind="validation"):
    draft = RequestDraft(kind, "Une journée le 12 avril, 8 tables.", soon())
    service.ask(project.id, ada.id, draft)
    return project.validations[-1]


def test_asked_then_posted_calling_the_admins(service, project, ada, mock_discord):
    validation = asked(service, project, ada)
    service.outbox.drain()

    kwargs = mock_discord.create_message.call_args.kwargs
    assert mock_discord.create_message.call_args.args == (POST,)
    assert kwargs["content"] == f"<@&{ROLE}> Une validation vous attend."
    assert kwargs["allowed_mentions"] == {"parse": [], "roles": [ROLE]}
    assert "Une journée le 12 avril" in kwargs["embeds"][0]["description"]
    assert kwargs["embeds"][0]["title"] == "Validation demandée"
    ids = [button["custom_id"] for button in kwargs["components"][0]["components"]]
    choices = ("agree", "suggestion", "objection", "no_opinion")
    assert ids == [answer_custom_id(c, validation.id) for c in choices]
    assert validation.message_id == "920000000000000001"
    assert (project.logs[-1].action, project.logs[-1].detail) == (
        "validation_asked",
        f"validation {soon().isoformat()}",
    )


def test_a_consultation_calls_the_admins_as_one(service, project, ada, mock_discord):
    asked(service, project, ada, "consultation")
    service.outbox.drain()

    kwargs = mock_discord.create_message.call_args.kwargs
    assert kwargs["content"] == f"<@&{ROLE}> Une consultation vous attend."
    assert kwargs["embeds"][0]["title"] == "Consultation demandée"


def test_an_info_is_no_request(service, project, ada):
    with pytest.raises(ValidationError) as refused:
        service.ask(project.id, ada.id, RequestDraft("info", "La salle est réservée.", soon()))

    assert refused.value.field == "kind"


def test_one_open_at_a_time(service, project, ada):
    first = asked(service, project, ada)

    with pytest.raises(ProjectStateError) as refused:
        asked(service, project, ada)

    assert (refused.value.code, refused.value.details) == (
        "PROJECT_VALIDATION_OPEN",
        {"id": first.id},
    )


@pytest.mark.parametrize(
    ("kind", "recap", "due_on", "field"),
    [
        ("validation", " ", soon(), "recap"),
        ("consultation", "Ok ?", None, "due_on"),
        ("validation", "Ok ?", soon(-1), "due_on"),
        ("vote", "Ok ?", soon(), "kind"),
        (None, "Ok ?", soon(), "kind"),
    ],
)
def test_a_kind_a_recap_and_a_day_to_come(service, project, ada, kind, recap, due_on, field):
    with pytest.raises(ValidationError) as refused:
        service.ask(project.id, ada.id, RequestDraft(kind, recap, due_on))

    assert refused.value.details["field"] == field


def test_answers_change_while_open_the_comment_kept_by_a_button(service, project, ada):
    validation = asked(service, project, ada)

    service.answer(validation.id, ada.id, ValidationAnswer("suggestion", " Trop tôt. "))
    service.answer(validation.id, ada.id, ValidationAnswer("agree", keep_comment=True))

    (answer,) = validation.answers
    assert (answer.choice, answer.comment) == ("agree", "Trop tôt.")
    service.answer(validation.id, ada.id, ValidationAnswer("agree"))
    assert answer.comment is None
    with pytest.raises(ValidationError):
        service.answer(validation.id, ada.id, ValidationAnswer("maybe"))


def test_an_objection_needs_its_reason(service, project, ada):
    validation = asked(service, project, ada)

    for comment in (None, "  "):
        with pytest.raises(ValidationError) as refused:
            service.answer(validation.id, ada.id, ValidationAnswer("objection", comment))
        assert refused.value.code == "PROJECT_OBJECTION_REASON"
    service.answer(validation.id, ada.id, ValidationAnswer("suggestion", "Plutôt mai."))
    service.answer(validation.id, ada.id, ValidationAnswer("objection", keep_comment=True))

    assert validation.answers[0].comment == "Plutôt mai."  # the reason kept is enough


def test_an_objection_is_posted_once_calling_who_asked(service, project, ada, bob, mock_discord):
    validation = asked(service, project, ada, "consultation")
    service.outbox.drain()
    mock_discord.create_message.reset_mock()

    service.answer(validation.id, bob.id, ValidationAnswer("objection", "Trop tôt."))
    service.answer(validation.id, bob.id, ValidationAnswer("objection", "Trop tôt."))  # same
    service.outbox.drain()

    (call,) = mock_discord.create_message.call_args_list
    assert call.args == (POST,)
    assert call.kwargs["content"].startswith(
        f"<@{ada.id}> ✋ Objection de <@{bob.id}> à la consultation : « Trop tôt. »"
    )
    assert call.kwargs["allowed_mentions"] == {"parse": [], "users": [ada.id]}


def test_an_objection_withdrawn_before_it_is_sent_is_not_posted(
    service, project, ada, mock_discord
):
    validation = asked(service, project, ada)
    service.outbox.drain()
    mock_discord.create_message.reset_mock()

    service.answer(validation.id, ada.id, ValidationAnswer("objection", "Trop tôt."))
    service.answer(validation.id, ada.id, ValidationAnswer("agree"))
    service.outbox.drain()

    mock_discord.create_message.assert_not_called()


def test_a_consultation_closed_by_the_lead_alone_its_conclusion_written_in_the_post(
    service, project, ada, bob, mock_discord
):
    project.lead_id = ada.id
    validation = asked(service, project, ada, "consultation")
    service.outbox.drain()

    with pytest.raises(UnauthorizedError) as refused:
        service.close(validation.id, bob.id, "Non.")
    assert refused.value.code == "PROJECT_NOT_LEAD"
    with pytest.raises(ValidationError):
        service.close(validation.id, ada.id, " ")  # a consultation's conclusion is required
    service.close(validation.id, ada.id, "Adopté : le 12 avril.")
    service.outbox.drain()

    assert (validation.conclusion, validation.outcome) == ("Adopté : le 12 avril.", None)
    assert mock_discord.update_message.call_args.kwargs["components"] == []  # no more buttons
    line = mock_discord.create_message.call_args.kwargs["content"]
    assert line == f"🗳️ Demande d'avis close par <@{ada.id}>. Conclusion : Adopté : le 12 avril."
    with pytest.raises(ProjectStateError) as again:
        service.answer(validation.id, bob.id, ValidationAnswer("agree"))
    assert again.value.code == "PROJECT_VALIDATION_CLOSED"


def test_without_a_lead_any_admin_closes_it(service, project, ada, bob):
    validation = asked(service, project, ada)

    service.close(validation.id, bob.id, "Adopté.")

    assert validation.closed_by_id == bob.id
    with pytest.raises(ValidationError):
        service.ask(project.id, ada.id, RequestDraft("validation", "Encore ?", soon(-3)))


def test_no_answer_once_the_project_ended(service, project, ada):
    validation = asked(service, project, ada)
    project.status = "dropped"

    with pytest.raises(ProjectStateError) as refused:
        service.answer(validation.id, ada.id, ValidationAnswer("agree"))

    assert refused.value.code == "PROJECT_CLOSED"


@pytest.mark.parametrize("end", ["finish", "drop"])
def test_an_ending_project_closes_its_request_uncounted_before_its_post_is_archived(
    service, project, ada, mock_discord, end
):
    validation = asked(service, project, ada)
    service.answer(validation.id, ada.id, ValidationAnswer("agree"))
    service.outbox.drain()
    mock_discord.reset_mock()

    getattr(service, end)(project.id, ada.id, "Fini.")
    service.outbox.drain()

    assert validation.closed_at is not None
    assert (validation.closed_by_id, validation.outcome, validation.conclusion) == (
        ada.id,
        None,
        None,
    )
    calls = [call[0] for call in mock_discord.mock_calls]
    assert calls.index("update_message") < calls.index("modify_channel")  # edited, then archived
    edited = mock_discord.update_message.call_args.kwargs
    assert edited["components"] == []
    assert "Close avec la fin du projet" in edited["embeds"][0]["description"]
    validation.due_on = soon(-1)
    assert service.close_due() == 0  # nothing left to count, nor to post


def test_nothing_closed_or_concluded_once_the_project_ended(service, project, ada):
    validation = asked(service, project, ada)
    service.close(validation.id, ada.id, None)  # counted: no quorum, no conclusion yet
    project.status = "done"

    with pytest.raises(ProjectStateError) as refused:
        service.conclude(validation.id, ada.id, "Trop tard.")

    assert refused.value.code == "PROJECT_CLOSED"
    assert validation.conclusion is None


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

    def test_objection_asks_its_reason_then_records_it(self, buttons, service, project, ada):
        validation = asked(service, project, ada)
        click = self.click(ada, answer_custom_id("objection", validation.id))
        sent = {
            **click,
            "type": MODAL_SUBMIT,
            "data": {
                "custom_id": f"projet:objection:{validation.id}",
                "components": [
                    {"type": 18, "component": {"custom_id": "reason", "value": "Trop tôt."}}
                ],
            },
        }

        with patch("core.services.project_interaction.interaction_actor_id", return_value=ada.id):
            form = buttons.handle(click)
            assert validation.answers == []  # nothing before the reason
            answer = buttons.handle(sent)

        assert form["type"] == MODAL
        assert form["data"]["custom_id"] == f"projet:objection:{validation.id}"
        assert answer["type"] == UPDATE
        assert (validation.answers[0].choice, validation.answers[0].comment) == (
            "objection",
            "Trop tôt.",
        )

    def test_objection_sent_without_a_reason(self, buttons, service, project, ada):
        validation = asked(service, project, ada)
        sent = {
            **self.click(ada, ""),
            "type": MODAL_SUBMIT,
            "data": {"custom_id": f"projet:objection:{validation.id}", "components": []},
        }

        with patch("core.services.project_interaction.interaction_actor_id", return_value=ada.id):
            answer = buttons.handle(sent)

        assert answer["data"]["content"] == MSG_NO_REASON

    def test_a_click_on_a_closed_one(self, buttons, service, project, ada):
        validation = asked(service, project, ada)
        service.close(validation.id, ada.id, "Fait.")

        with patch("core.services.project_interaction.interaction_actor_id", return_value=ada.id):
            answer = buttons.handle(self.click(ada, answer_custom_id("agree", validation.id)))

        assert answer["data"]["content"] == MSG_VALIDATION_CLOSED


class TestCountedValidations:
    @pytest.fixture
    def cyd(self, db_session):
        return UserFactory(db_session, name="Cyd")

    @pytest.fixture
    def admins(self, service, ada, bob, cyd):
        with patch.object(service.repo, "admins", return_value=[ada, bob, cyd]):
            yield [ada, bob, cyd]

    @staticmethod
    def answer(service, validation, user, choice):
        comment = "Pas comme ça." if choice == "objection" else None
        service.answer(validation.id, user.id, ValidationAnswer(choice, comment))

    def test_the_rules_are_frozen_when_asked(self, service, project, ada, vote_rules):
        vote_rules.update(majority="unanimity", min_votes=1, early=False)
        validation = asked(service, project, ada)
        consultation_project = project  # a consultation keeps none
        vote_rules.update(majority="simple", min_votes=5, early=True)

        assert (validation.majority, validation.min_votes, validation.closes_early) == (
            "unanimity",
            1,
            False,
        )
        service.close(validation.id, ada.id, None)
        assert validation.outcome == "no_quorum"  # no answer: under even 1 vote
        consultation = asked(service, consultation_project, ada, "consultation")
        assert (consultation.majority, consultation.min_votes, consultation.closes_early) == (
            None,
            None,
            False,
        )

    @pytest.mark.parametrize(
        ("choices", "outcome"),
        [
            (("agree", "suggestion", "objection"), "adopted"),  # 2 of 3: two thirds reached
            (("agree", "objection", "objection"), "rejected"),
            (("agree", "no_opinion", "no_opinion"), "no_quorum"),  # Sans avis never counts
        ],
    )
    def test_closed_after_its_day_counted(
        self, service, project, admins, mock_discord, vote_rules, choices, outcome
    ):
        vote_rules["early"] = False
        validation = asked(service, project, admins[0])
        for user, choice in zip(admins, choices, strict=True):
            self.answer(service, validation, user, choice)
        assert service.close_due() == 0  # its day has not passed
        validation.due_on = soon(-1)
        service.outbox.drain()
        mock_discord.create_message.reset_mock()

        assert service.close_due() == 1
        service.outbox.drain()

        assert (validation.outcome, validation.closed_by_id) == (outcome, None)
        assert validation.closed_at is not None
        assert (project.logs[-1].action, project.logs[-1].user_id) == ("validation_counted", None)
        line = mock_discord.create_message.call_args.kwargs["content"]
        assert line.startswith("🗳️ Validation close. **")
        assert mock_discord.update_message.call_args.kwargs["components"] == []

    def test_closed_once_every_admin_answered_if_so_asked(self, service, project, admins):
        validation = asked(service, project, admins[0])

        self.answer(service, validation, admins[0], "agree")
        self.answer(service, validation, admins[1], "agree")
        assert validation.closed_at is None
        self.answer(service, validation, admins[2], "no_opinion")

        assert validation.outcome == "no_quorum"  # 2 for: under the 3 votes needed

    def test_a_minimum_of_one_lets_a_lone_answer_decide(
        self, service, project, admins, vote_rules
    ):
        vote_rules.update(min_votes=1, early=False)
        validation = asked(service, project, admins[0])
        self.answer(service, validation, admins[1], "agree")
        service.close(validation.id, admins[0].id, None)
        assert validation.outcome == "adopted"

    def test_not_closed_early_when_not_asked_so(self, service, project, admins, vote_rules):
        vote_rules["early"] = False
        validation = asked(service, project, admins[0])

        for user in admins:
            self.answer(service, validation, user, "agree")

        assert validation.closed_at is None

    def test_the_lead_closes_it_before_counted_with_a_conclusion(
        self, service, project, admins, mock_discord, vote_rules
    ):
        vote_rules["early"] = False
        ada = admins[0]
        project.lead_id = ada.id
        validation = asked(service, project, ada)
        for user in admins:
            self.answer(service, validation, user, "agree")
        service.outbox.drain()
        mock_discord.create_message.reset_mock()

        service.close(validation.id, ada.id, "On part sur le 12 avril.")
        service.outbox.drain()

        assert (validation.outcome, validation.closed_by_id) == ("adopted", ada.id)
        (call,) = mock_discord.create_message.call_args_list  # the outcome alone
        assert call.kwargs["content"] == (
            "🗳️ Validation close. **Validée** : 3 pour, 0 contre. "
            "Conclusion : On part sur le 12 avril."
        )
        assert [entry.action for entry in project.logs[-2:]] == [
            "validation_counted",
            "validation_concluded",
        ]
        assert validated_frame(project) is validation

    def test_a_conclusion_written_once_it_closed(self, service, project, admins, mock_discord):
        ada, bob = admins[0], admins[1]
        project.lead_id = ada.id
        validation = asked(service, project, ada)
        validation.due_on = soon(-1)
        service.close_due()
        service.outbox.drain()

        with pytest.raises(UnauthorizedError):
            service.conclude(validation.id, bob.id, "Non.")
        service.conclude(validation.id, ada.id, "Faute de votes, on en reparle en réunion.")
        service.outbox.drain()

        assert validation.conclusion == "Faute de votes, on en reparle en réunion."
        line = mock_discord.create_message.call_args.kwargs["content"]
        assert line == (
            f"🗳️ Conclusion de la validation, par <@{ada.id}> : "
            "Faute de votes, on en reparle en réunion."
        )
        with pytest.raises(ProjectStateError) as again:
            service.conclude(validation.id, ada.id, "Encore.")
        assert again.value.code == "PROJECT_NOT_CONCLUDABLE"

    def test_only_a_closed_validation_takes_a_later_conclusion(self, service, project, ada):
        validation = asked(service, project, ada)
        consultation_project = project

        with pytest.raises(ProjectStateError):
            service.conclude(validation.id, ada.id, "Trop tôt.")  # still open
        service.close(validation.id, ada.id, None)
        consultation = asked(service, consultation_project, ada, "consultation")
        service.close(consultation.id, ada.id, "Vu.")
        with pytest.raises(ProjectStateError):
            service.conclude(consultation.id, ada.id, "Autre.")

    def test_no_frame_without_an_adopted_validation(self, service, project, ada):
        validation = asked(service, project, ada)
        service.close(validation.id, ada.id, None)

        assert validation.outcome == "no_quorum"
        assert validated_frame(project) is None
