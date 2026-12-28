"""Tests for ProjectService: the admins' projects, their forum post, its tags, and their types."""

from datetime import date
from unittest.mock import patch

import pytest

from core.exceptions import DiscordAPIError, NotFoundError, ProjectStateError, ValidationError
from core.models import DiscordTask, Project, ProjectKind
from core.repositories.project import ProjectFilters
from core.services.discord_outbox import DiscordOutboxService
from core.services.project import ProjectDraft, ProjectService, post_url
from core.services.project_progress import ProjectProgressService
from core.services.todo import TodoDraft, TodoService
from tests.factories import UserFactory

FORUM = "910000000000000001"
GUILD = "910000000000000009"
POST = "910000000000000123"


class FakeForum:
    """The forum and its posts as Discord would answer: tags get ids once sent."""

    def __init__(self):
        self.tags: list[dict] = []
        self.posts: dict[str, dict] = {}
        self.next_id = 1

    def get_channel(self, channel_id):
        if channel_id == FORUM:
            return {"id": FORUM, "available_tags": [dict(tag) for tag in self.tags]}
        if channel_id not in self.posts:
            raise DiscordAPIError("Unknown Channel", status_code=404)
        return self.posts[channel_id]

    def _id(self):
        self.next_id += 1
        return f"9200000000000000{self.next_id:02d}"

    def modify_channel(self, channel_id, **fields):
        if channel_id == FORUM:
            self.tags = [
                {**tag, "id": tag.get("id") or self._id()} for tag in fields["available_tags"]
            ]
            return {"available_tags": self.tags}
        self.posts[channel_id].update(fields)
        return self.posts[channel_id]

    def create_forum_post(self, forum_id, name, message, applied_tags=None):
        post_id = self._id()
        self.posts[post_id] = {
            "parent_id": forum_id,
            "name": name,
            "message": message,
            "applied_tags": applied_tags,
            "archived": False,
        }
        return {"id": post_id}

    def tag_names(self, post_id):
        names = {tag["id"]: tag["name"] for tag in self.tags}
        return [names[tag] for tag in self.posts[post_id]["applied_tags"]]


@pytest.fixture
def forum(mock_discord):
    fake = FakeForum()
    mock_discord.get_channel.side_effect = fake.get_channel
    mock_discord.modify_channel.side_effect = fake.modify_channel
    mock_discord.create_forum_post.side_effect = fake.create_forum_post
    mock_discord.create_message.return_value = {"id": "msg"}
    return fake


@pytest.fixture
def settings():
    values = {"PROJECTS_FORUM_ID": FORUM, "DISCORD_GUILD_ID": GUILD}
    with patch("core.services.setting.SettingsService.get", lambda self, key: values.get(key)):
        yield values


@pytest.fixture
def service(db_session, mock_discord, forum, settings):
    """The service on an empty outbox, with no project and two types."""
    db_session.query(DiscordTask).filter_by(status="pending").delete()
    db_session.query(Project).delete()
    db_session.query(ProjectKind).delete()
    return ProjectService(outbox=DiscordOutboxService(discord_service=mock_discord))


@pytest.fixture
def event(db_session):
    kind = ProjectKind(name="Événement")
    db_session.add(kind)
    db_session.flush()
    return kind


@pytest.fixture
def tool(db_session):
    kind = ProjectKind(name="Outil")
    db_session.add(kind)
    db_session.flush()
    return kind


@pytest.fixture
def ada(db_session):
    user = UserFactory(db_session, name="Ada")
    user.admin_seen = True
    db_session.flush()
    return user.id


@pytest.fixture
def bob(db_session):
    user = UserFactory(db_session, name="Bob")
    user.admin_seen = True
    db_session.flush()
    return user.id


@pytest.fixture
def progress(service):
    """Hold, resume and news, on the same outbox."""
    return ProjectProgressService(outbox=service.outbox)


def _actions(project):
    return [entry.action for entry in project.logs]


def _draft(kind, **fields):
    return ProjectDraft(**{"title": "Convention", "kind_id": kind.id, **fields})


class TestCreate:
    def test_the_bot_opens_its_post_with_its_tags(self, service, forum, event, ada):
        project = service.create(_draft(event, opening="Un samedi, 8 tables.", lead_id=ada), ada)
        service.outbox.drain()

        assert (project.status, project.lead_id, project.idle_days) == ("idea", ada, 21)
        assert _actions(project) == ["created"]
        post = forum.posts[project.post_id]
        assert post["name"] == "Convention"
        assert forum.tag_names(project.post_id) == ["Événement", "Idée"]
        assert f"Proposé par <@{ada}>" in post["message"]["content"]
        assert "Un samedi, 8 tables." in post["message"]["content"]
        assert post["message"]["allowed_mentions"] == {"parse": []}
        assert event.tag_id == post["applied_tags"][0]
        assert post_url(project) == f"https://discord.com/channels/{GUILD}/{project.post_id}"

    def test_a_post_brought_in_by_its_link(self, service, forum, event, ada):
        forum.posts[POST] = {"parent_id": FORUM, "name": "Ancien titre"}

        link = f"https://discord.com/channels/{GUILD}/{POST}"
        project = service.create(_draft(event, post=link, opening="ignoré"), ada)
        service.outbox.drain()

        assert (project.post_id, project.opening) == (POST, None)
        assert _actions(project) == ["imported"]
        assert forum.posts[POST]["name"] == "Convention"
        assert forum.tag_names(POST) == ["Événement", "Idée"]

    def test_a_post_already_a_project_is_refused(self, service, forum, event, ada):
        known = service.create(_draft(event, post=POST), ada)

        with pytest.raises(ProjectStateError) as error:
            service.create(_draft(event, post=POST), ada)

        assert error.value.code == "PROJECT_POST_KNOWN"
        assert error.value.details == {"id": known.id}

    @pytest.mark.parametrize(
        ("fields", "field"),
        [
            ({"title": " "}, "title"),
            ({"title": "x" * 101}, "title"),
            ({"kind_id": None}, "kind_id"),
            ({"idle_days": 0}, "idle_days"),
            ({"idle_days": 366}, "idle_days"),
            ({"opening": "x" * 1801}, "opening"),
            ({"post": "pas un lien"}, "post"),
        ],
    )
    def test_refused_when_badly_written(self, service, event, ada, fields, field):
        with pytest.raises(ValidationError) as error:
            service.create(_draft(event, **fields), ada)

        assert error.value.field == field

    def test_only_an_admin_seen_is_in_charge(self, service, db_session, event, ada):
        member = UserFactory(db_session, name="Membre").id

        with pytest.raises(ValidationError) as error:
            service.create(_draft(event, lead_id=member), ada)

        assert error.value.code == "PROJECT_LEAD_NOT_ADMIN"

    def test_an_unknown_type_is_refused(self, service, event, ada):
        with pytest.raises(NotFoundError):
            service.create(ProjectDraft("Convention", event.id + 1000), ada)

    def test_nothing_without_a_forum(self, service, settings, event, ada):
        settings.pop("PROJECTS_FORUM_ID")

        with pytest.raises(ProjectStateError) as error:
            service.create(_draft(event), ada)

        assert error.value.code == "PROJECT_NO_FORUM"

    def test_its_deadline_is_its_own(self, service, event, ada):
        project = service.create(_draft(event, due_on=date(2027, 4, 12)), ada)

        assert project.due_on == date(2027, 4, 12)
        assert _actions(project) == ["created"]


class TestUpdate:
    def test_each_change_logged_and_shown_on_the_post(self, service, forum, event, tool, ada, bob):
        project = service.create(_draft(event), ada)
        service.outbox.drain()

        changes = {
            "title": "Convention 2027",
            "kind_id": tool.id,
            "idle_days": 14,
            "lead_id": bob,
            "status": "active",
        }
        project = service.update(project.id, ada, changes)
        service.outbox.drain()

        assert _actions(project)[1:] == [
            "edited",
            "kind_set",
            "idle_set",
            "lead_set",
            "status_set",
        ]
        assert [entry.detail for entry in project.logs[1:]] == [
            "Convention 2027",
            "Outil",
            "14",
            bob,
            "active",
        ]
        assert forum.posts[project.post_id]["name"] == "Convention 2027"
        assert forum.tag_names(project.post_id) == ["Outil", "En cours"]

    def test_a_new_deadline_is_recalled_again(self, service, event, ada):
        project = service.create(_draft(event, due_on=date(2027, 4, 12)), ada)
        project.due_soon_reminded = project.due_late_reminded = True

        project = service.update(project.id, ada, {"due_on": date(2027, 5, 3)})
        assert (project.due_on, project.due_soon_reminded, project.due_late_reminded) == (
            date(2027, 5, 3),
            False,
            False,
        )
        project = service.update(project.id, ada, {"due_on": None})

        assert project.due_on is None
        assert [(e.action, e.detail) for e in project.logs[1:]] == [
            ("due_set", "2027-05-03"),
            ("due_removed", None),
        ]

    def test_never_before_the_day_of_an_open_task(self, service, event, ada):
        project = service.create(_draft(event, due_on=date(2027, 4, 12)), ada)
        tasks = TodoService(outbox=service.outbox)
        tasks.create(TodoDraft("Salle", due_on=date(2027, 4, 1), project_id=project.id), ada)
        done = tasks.create(
            TodoDraft("Devis", due_on=date(2027, 4, 5), project_id=project.id), ada
        )
        tasks.finish(done.id, ada)

        with pytest.raises(ProjectStateError) as error:
            service.update(project.id, ada, {"due_on": date(2027, 3, 31)})

        assert error.value.code == "PROJECT_DEADLINE_BEFORE_TASK"
        assert error.value.details == {"due_on": "2027-04-01", "title": "Salle"}
        # A finished task's day no longer holds it back; none at all is always possible.
        assert service.update(project.id, ada, {"due_on": date(2027, 4, 1)}).due_on == date(
            2027, 4, 1
        )
        assert service.update(project.id, ada, {"due_on": None}).due_on is None

    def test_what_does_not_change_is_not_logged(self, service, event, ada):
        project = service.create(_draft(event), ada)

        project = service.update(project.id, ada, {"title": "Convention", "lead_id": None})

        assert _actions(project) == ["created"]

    def test_a_lead_removed(self, service, event, ada):
        project = service.create(_draft(event, lead_id=ada), ada)

        project = service.update(project.id, ada, {"lead_id": None})

        assert project.lead_id is None
        assert _actions(project)[1:] == ["lead_removed"]

    @pytest.mark.parametrize(
        ("changes", "field"),
        [
            ({"status": "done"}, "status"),
            ({"status": "paused"}, "status"),
            ({"idle_days": None}, "idle_days"),
        ],
    )
    def test_refused_changes(self, service, event, ada, changes, field):
        project = service.create(_draft(event), ada)

        with pytest.raises(ValidationError) as error:
            service.update(project.id, ada, changes)

        assert error.value.field == field

    def test_on_hold_its_status_changes_by_resuming(self, service, progress, event, ada):
        project = service.create(_draft(event), ada)
        progress.put_on_hold(project.id, ada, "Budget")

        with pytest.raises(ProjectStateError) as error:
            service.update(project.id, ada, {"status": "active"})
        project = service.update(project.id, ada, {"status": "paused", "title": "Convention 27"})

        assert error.value.code == "PROJECT_ON_HOLD"
        assert (project.status, project.title) == ("paused", "Convention 27")

    def test_an_ended_project_does_not_change(self, service, event, ada):
        project = service.create(_draft(event), ada)
        service.finish(project.id, ada)

        with pytest.raises(ProjectStateError) as error:
            service.update(project.id, ada, {"title": "Autre"})

        assert error.value.code == "PROJECT_CLOSED"

    def test_an_unknown_project(self, service, ada):
        with pytest.raises(NotFoundError):
            service.update(1_000_000, ada, {})


class TestEnd:
    def test_finished_its_post_says_so_then_is_archived(
        self, service, forum, mock_discord, event, ada
    ):
        project = service.create(_draft(event), ada)
        service.outbox.drain()

        project = service.finish(project.id, ada, "  En ligne le 15.  ")
        service.outbox.drain()

        assert (project.status, project.end_note) == ("done", "En ligne le 15.")
        assert project.ended_at is not None
        assert _actions(project)[-1] == "finished"
        line = mock_discord.create_message.call_args
        assert line.args == (project.post_id,)
        assert line.kwargs["content"].startswith(
            f"✅ Projet terminé par <@{ada}> : En ligne le 15."
        )
        assert line.kwargs["allowed_mentions"] == {"parse": []}
        assert forum.posts[project.post_id]["archived"] is True
        assert forum.tag_names(project.post_id) == ["Événement", "Terminé"]

    def test_finishing_may_finish_its_tasks_still_open(self, service, event, ada, bob):
        tasks = TodoService(outbox=service.outbox)
        project = service.create(_draft(event), ada)
        done = tasks.finish(tasks.create(TodoDraft("Salle", project_id=project.id), ada).id, ada)
        left = tasks.create(TodoDraft("Affiche", project_id=project.id), ada)

        project = service.finish(project.id, bob, finish_tasks=True)

        assert left.done_at is not None
        assert (left.done_by_id, left.assignee_id) == (bob, bob)
        assert done.done_by_id == ada
        assert [(e.action, e.detail) for e in project.logs[-2:]] == [
            ("task_done", "Affiche"),
            ("finished", None),
        ]

    def test_finishing_leaves_its_tasks_in_the_todo_unless_asked(self, service, event, ada):
        tasks = TodoService(outbox=service.outbox)
        project = service.create(_draft(event), ada)
        left = tasks.create(TodoDraft("Affiche", project_id=project.id), ada)

        service.finish(project.id, ada)

        assert left.done_at is None

    def test_abandoned_needs_a_reason(self, service, event, ada):
        project = service.create(_draft(event), ada)

        with pytest.raises(ValidationError) as error:
            service.drop(project.id, ada, " ")

        assert error.value.field == "note"

    def test_abandoned_for_a_reason(self, service, forum, mock_discord, event, ada):
        project = service.create(_draft(event), ada)

        project = service.drop(project.id, ada, "Pas assez de MJ.")
        service.outbox.drain()

        assert (project.status, project.end_note) == ("dropped", "Pas assez de MJ.")
        assert "🛑 Projet abandonné" in mock_discord.create_message.call_args.kwargs["content"]
        assert forum.tag_names(project.post_id) == ["Événement", "Abandonné"]
        assert forum.posts[project.post_id]["archived"] is True

    def test_ended_once(self, service, event, ada):
        project = service.create(_draft(event), ada)
        service.finish(project.id, ada)

        with pytest.raises(ProjectStateError) as error:
            service.drop(project.id, ada, "Raison")

        assert error.value.code == "PROJECT_CLOSED"

    def test_reopened_under_way_its_post_back(self, service, forum, mock_discord, event, ada):
        project = service.create(_draft(event), ada)
        service.finish(project.id, ada, "Fini")
        service.outbox.drain()

        project = service.reopen(project.id, ada)
        service.outbox.drain()

        assert (project.status, project.ended_at, project.end_note) == ("active", None, None)
        assert mock_discord.create_message.call_args.kwargs["content"] == (
            f"🔁 Projet rouvert par <@{ada}>."
        )
        assert forum.posts[project.post_id]["archived"] is False
        assert forum.tag_names(project.post_id) == ["Événement", "En cours"]

    def test_an_open_project_is_not_reopened(self, service, event, ada):
        project = service.create(_draft(event), ada)

        with pytest.raises(ProjectStateError) as error:
            service.reopen(project.id, ada)

        assert error.value.code == "PROJECT_NOT_CLOSED"


class TestPost:
    def test_a_post_deleted_by_hand_is_left_alone(self, service, forum, event, ada):
        project = service.create(_draft(event), ada)
        service.outbox.drain()
        del forum.posts[project.post_id]

        service.update(project.id, ada, {"title": "Autre"})
        service.outbox.drain()

        assert service.outbox.count_by_status().get("failed", 0) == 0

    def test_a_post_out_of_the_forum_is_not_tagged(self, service, forum, event, ada):
        forum.posts[POST] = {"parent_id": "autre-forum", "name": "Ailleurs"}

        service.create(_draft(event, post=POST), ada)
        service.outbox.drain()

        assert forum.posts[POST]["name"] == "Ailleurs"
        assert forum.tags == []

    def test_the_forum_keeps_its_other_tags(self, service, forum, event, ada):
        forum.tags = [{"id": "920000000000000099", "name": "Urgent", "moderated": True}]

        service.create(_draft(event), ada)
        service.outbox.drain()

        assert [tag["name"] for tag in forum.tags] == ["Urgent", "Événement", "Idée"]
        assert forum.tags[0] == {"id": "920000000000000099", "name": "Urgent", "moderated": True}

    def test_an_existing_tag_is_used_whatever_its_case(self, service, forum, event, ada):
        forum.tags = [{"id": "920000000000000098", "name": "idée"}]

        project = service.create(_draft(event), ada)
        service.outbox.drain()

        assert forum.posts[project.post_id]["applied_tags"][1] == "920000000000000098"


class TestInterest:
    def test_interested_then_no_longer(self, service, event, ada, bob):
        project = service.create(_draft(event), ada)

        project = service.set_interest(project.id, bob, True)
        project = service.set_interest(project.id, bob, True)
        assert [each.user_id for each in project.interests] == [bob]

        project = service.set_interest(project.id, bob, False)
        assert project.interests == []
        assert _actions(project)[1:] == ["interested", "uninterested"]


class TestKinds:
    def test_a_type_made_renamed_then_deleted_with_its_tag(self, service, forum):
        kind = service.create_kind("  Achat ")
        service.outbox.drain()
        assert kind.name == "Achat"
        assert [tag["name"] for tag in forum.tags] == ["Achat"]
        assert kind.tag_id == forum.tags[0]["id"]

        service.rename_kind(kind.id, "Achats")
        service.outbox.drain()
        assert [tag["name"] for tag in forum.tags] == ["Achats"]

        service.delete_kind(kind.id)
        service.outbox.drain()
        assert forum.tags == []
        assert service.list_kinds() == []

    def test_a_name_taken_whatever_its_case(self, service, event):
        with pytest.raises(ValidationError) as error:
            service.create_kind("événement")

        assert error.value.code == "PROJECT_KIND_TAKEN"

    def test_renamed_to_its_own_name(self, service, event):
        assert service.rename_kind(event.id, "Événement").name == "Événement"

    def test_a_type_with_projects_stays(self, service, event, ada):
        service.create(_draft(event), ada)

        with pytest.raises(ProjectStateError) as error:
            service.delete_kind(event.id)

        assert error.value.code == "PROJECT_KIND_USED"

    def test_no_more_types_than_the_forum_takes_tags(self, service, db_session):
        db_session.add_all(ProjectKind(name=f"Type {n}") for n in range(15))
        db_session.flush()

        with pytest.raises(ProjectStateError) as error:
            service.create_kind("Un de trop")

        assert (error.value.code, error.value.details) == (
            "PROJECT_TOO_MANY_KINDS",
            {"limit": 15},
        )


class TestLists:
    def test_views_and_counts(self, service, event, tool, ada, bob):
        idea = service.create(_draft(event, title="Idée"), ada)
        active = service.create(_draft(tool, title="En cours", lead_id=bob), ada)
        service.update(active.id, ada, {"status": "active"})
        paused = service.create(_draft(event, title="En attente"), ada)
        ProjectProgressService(outbox=service.outbox).put_on_hold(paused.id, ada, "Budget")
        service.set_interest(paused.id, bob, True)
        ended = service.create(_draft(event, title="Fini"), ada)
        service.finish(ended.id, ada)

        def titles(**filters):
            page = service.list_paginated(ProjectFilters(**filters), 1, 20)
            return [project.title for project in page.items]

        assert titles() == ["En cours", "Idée", "En attente"]
        assert titles(view="mine", user_id=bob) == ["En cours", "En attente"]
        assert titles(view="waiting") == ["En attente"]
        assert titles(view="closed") == ["Fini"]
        assert titles(kind_id=tool.id) == ["En cours"]
        assert titles(search="bob") == ["En cours", "En attente"]
        assert service.counts(bob) == {
            "open": 3,
            "mine": 2,
            "to_answer": 0,
            "waiting": 1,
            "closed": 1,
        }
        assert idea.id in [
            project.id for project in service.list_paginated(ProjectFilters(), 1, 20).items
        ]

    def test_open_ones_by_their_deadline(self, service, event, ada):
        service.create(_draft(event, title="Sans date"), ada)
        service.create(_draft(event, title="Plus tard", due_on=date(2027, 6, 1)), ada)
        service.create(_draft(event, title="Bientôt", due_on=date(2027, 2, 1)), ada)

        page = service.list_paginated(ProjectFilters(), 1, 20)

        assert [project.title for project in page.items] == ["Bientôt", "Plus tard", "Sans date"]

    def test_the_admins_are_those_seen(self, service, db_session, ada, bob):
        member = UserFactory(db_session, name="Membre").id

        seen = [admin.id for admin in service.admins()]
        # The database may hold other admins (the dev one): only the order of these matters.
        assert [user for user in seen if user in (ada, bob, member)] == [ada, bob]


class TestHoldResumeInform:
    def test_put_on_hold_says_why_in_its_post_and_tag(
        self, service, progress, forum, mock_discord, event, ada
    ):
        project = service.create(_draft(event), ada)
        service.outbox.drain()

        project = progress.put_on_hold(project.id, ada, "  La réponse de la mairie  ")
        service.outbox.drain()

        assert (project.status, project.waiting_for) == ("paused", "La réponse de la mairie")
        assert (project.logs[-1].action, project.logs[-1].detail) == (
            "on_hold",
            "La réponse de la mairie",
        )
        assert mock_discord.create_message.call_args.kwargs["content"] == (
            f"⏳ Projet mis en attente par <@{ada}>. Il attend : La réponse de la mairie"
        )
        assert forum.tag_names(project.post_id) == ["Événement", "En attente"]

    def test_put_on_hold_needs_a_reason_and_happens_once(self, service, progress, event, ada):
        project = service.create(_draft(event), ada)

        with pytest.raises(ValidationError) as missing:
            progress.put_on_hold(project.id, ada, "  ")
        progress.put_on_hold(project.id, ada, "Budget")
        with pytest.raises(ProjectStateError) as twice:
            progress.put_on_hold(project.id, ada, "Encore")

        assert missing.value.field == "note"
        assert twice.value.code == "PROJECT_ON_HOLD"

    @pytest.mark.parametrize(
        ("message", "line"),
        [
            (None, "▶️ Projet repris par <@{ada}>."),
            ("Salle trouvée", "▶️ Projet repris par <@{ada}> : Salle trouvée"),
        ],
    )
    def test_resumed_under_way_with_a_message_if_any(
        self, service, progress, forum, mock_discord, event, ada, message, line
    ):
        project = service.create(_draft(event), ada)
        progress.put_on_hold(project.id, ada, "Budget")
        service.outbox.drain()

        project = progress.resume(project.id, ada, message)
        service.outbox.drain()

        assert (project.status, project.waiting_for) == ("active", None)
        assert (project.logs[-1].action, project.logs[-1].detail) == ("resumed", message)
        assert mock_discord.create_message.call_args.kwargs["content"] == line.format(ada=ada)
        assert forum.tag_names(project.post_id) == ["Événement", "En cours"]

    def test_only_a_project_on_hold_is_resumed(self, service, progress, event, ada):
        project = service.create(_draft(event), ada)

        with pytest.raises(ProjectStateError) as error:
            progress.resume(project.id, ada)

        assert error.value.code == "PROJECT_NOT_ON_HOLD"

    def test_news_posted_and_kept_in_the_log(
        self, service, progress, forum, mock_discord, event, ada
    ):
        project = service.create(_draft(event), ada)
        progress.put_on_hold(project.id, ada, "Budget")
        service.outbox.drain()

        project = progress.inform(project.id, ada, " Devis reçu : 300 €. ")
        service.outbox.drain()

        assert project.status == "paused"
        assert (project.logs[-1].action, project.logs[-1].detail) == (
            "informed",
            "Devis reçu : 300 €.",
        )
        message = mock_discord.create_message.call_args
        assert message.args == (project.post_id,)
        assert message.kwargs["content"] == f"📣 Info de <@{ada}> : Devis reçu : 300 €."
        assert message.kwargs["allowed_mentions"] == {"parse": []}

    def test_news_needs_its_text_and_an_open_project(self, service, progress, event, ada):
        project = service.create(_draft(event), ada)

        with pytest.raises(ValidationError):
            progress.inform(project.id, ada, "x" * 1501)
        service.finish(project.id, ada)
        with pytest.raises(ProjectStateError) as error:
            progress.inform(project.id, ada, "Trop tard")

        assert error.value.code == "PROJECT_CLOSED"

    def test_ending_forgets_what_it_waited_for(self, service, progress, event, ada):
        project = service.create(_draft(event), ada)
        progress.put_on_hold(project.id, ada, "Budget")

        project = service.drop(project.id, ada, "Plus de budget")

        assert (project.status, project.waiting_for) == ("dropped", None)
