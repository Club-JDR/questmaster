"""The admins' todo: tasks any of them takes, comments and finishes.

Besides those the admins write, a report becomes one by itself, so do the failed Discord
tasks (a single open one counts them), and an admin makes one of a member's message: that
message is marked once someone took the task, and answered when it is finished.

A task lives here; the bot mirrors each open one as a message of the admins' channel
(``ADMIN_CHANNEL_ID``), through the outbox, and removes it once the task is finished.
Every change is logged (who, what, when). Once a day, the tasks near or past their
deadline, or left without a change for a week, are recalled: their message is posted
again, mentioning who took them, else the admins' role; a paused project's are not. A year
after its end a task is deleted, but a project's: only monthly counts stay.

A task made for an admins' project is one of its steps: finishing it, or its going past its
day, writes it in the project's log, and the project's card places it on its timeline. Its day
is never after the project's deadline: it is refused, unless the deadline moves to it. It is
posted in the admins' channel only when the admin says so (``in_channel``); the others are
recalled in the project's post, before and after their day only (never for a week idle).
It may wait on other tasks of its project (``todo_dependency``): neither posted nor recalled
before they are done.

A request recognised by a template (``TodoTemplateService``) gets its subtasks, and maybe
a button of its own (a link: creating the game system asked for, sanctioning the person…).

Who may act is the callers' check (the admin role, on the API and on Discord).
"""

import logging
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, timedelta
from urllib.parse import urlsplit

from sqlalchemy.exc import IntegrityError

from config.constants import (
    AGE_BRACKET_LABELS,
    AGE_BRACKET_MINOR,
    AGE_BRACKET_RECHECK,
    ALERT_REASONS,
    FORMER_MEMBER_NAME,
    PROJECT_LOG_TASK_DONE,
    PROJECT_LOG_TASK_LATE,
    PROJECT_PAUSED,
    TODO_BODY_MAX_LENGTH,
    TODO_CLUB_GIF,
    TODO_COMMENT_MAX_LENGTH,
    TODO_DONE,
    TODO_LOG_AFTER_SET,
    TODO_LOG_ALERTED,
    TODO_LOG_COMMENTED,
    TODO_LOG_CREATED,
    TODO_LOG_DEPARTED,
    TODO_LOG_DUE_REMOVED,
    TODO_LOG_DUE_SET,
    TODO_LOG_EDITED,
    TODO_LOG_FINISHED,
    TODO_LOG_GM_ROLE_GIVEN,
    TODO_LOG_MODERATION_POST,
    TODO_LOG_POSTED,
    TODO_LOG_RELEASED,
    TODO_LOG_REMINDED,
    TODO_LOG_REOPENED,
    TODO_LOG_REPLIED,
    TODO_LOG_REPORTED,
    TODO_LOG_RETURNED,
    TODO_LOG_STEP_ADDED,
    TODO_LOG_STEP_CHECKED,
    TODO_LOG_STEP_REMOVED,
    TODO_LOG_STEP_UNCHECKED,
    TODO_LOG_SYSTEM_CREATED,
    TODO_LOG_TAKEN,
    TODO_LOG_UNBLOCKED,
    TODO_LOG_UNPOSTED,
    TODO_MAX_PICTURES,
    TODO_MAX_STEPS,
    TODO_ORIGIN_REPORT_OTHER,
    TODO_ORIGIN_REPORT_PERSON,
    TODO_REMINDER_DAYS_BEFORE,
    TODO_REMINDER_IDLE,
    TODO_REMINDER_IDLE_DAYS,
    TODO_REMINDER_LATE,
    TODO_REMINDER_SOON,
    TODO_REPLY_GIF_MAX_LENGTH,
    TODO_REPLY_MAX_LENGTH,
    TODO_REPORT_STEP,
    TODO_RETENTION_DAYS,
    TODO_SOURCE_AGE,
    TODO_SOURCE_AGE_REQUEST,
    TODO_SOURCE_DEPARTURE,
    TODO_SOURCE_GM_ROLE,
    TODO_SOURCE_MANUAL,
    TODO_SOURCE_MESSAGE,
    TODO_SOURCE_NEWS,
    TODO_SOURCE_REPORT,
    TODO_SOURCE_SYSTEM,
    TODO_STEP_MAX_LENGTH,
    TODO_SYSTEM_PAGE,
    TODO_TAKEN,
    TODO_TITLE_MAX_LENGTH,
    TODO_UNASSIGNED,
)
from core.exceptions import NotFoundError, TodoStateError, ValidationError
from core.extensions import db
from core.models import (
    Game,
    Media,
    Post,
    Todo,
    TodoLog,
    TodoPicture,
    TodoRecap,
    TodoReplySetting,
    TodoStep,
    User,
)
from core.repositories.base import Pagination
from core.repositories.todo import (
    TodoFilters,
    TodoRecapRepository,
    TodoReplyRepository,
    TodoRepository,
)
from core.services.discord_outbox import (
    KEEP_TODO_PICTURES_TASK,
    MARK_TODO_ORIGIN_TASK,
    OPEN_MODERATION_POST_TASK,
    REMIND_TODO_TASK,
    REPLY_TODO_TASK,
    SYNC_TODO_MESSAGE_TASK,
    DiscordOutboxService,
)
from core.services.media import MediaService
from core.services.project import ProjectService, log_change
from core.services.project_discord import REMIND_PROJECT_STEP_TASK
from core.services.setting import SettingsService
from core.services.system import SystemService
from core.services.todo_dependency import (
    check_day,
    is_blocked,
    open_blockers,
    released_by,
    set_blockers,
)
from core.services.todo_template import TodoTemplateService, button_of
from core.utils.project_message import is_closed
from core.utils.timezone import now_utc, to_local
from core.utils.todo_detection import first_url, guess_system, normalize
from core.utils.todo_message import asks_gm_role, can_open_moderation_post, can_reply, today

logger = logging.getLogger(__name__)

#: What is left to do on the monthly news' draft.
_NEWS_STEPS = (
    "Raconter les temps forts du mois, et relire le texte",
    "Choisir la couverture, et vérifier son texte alternatif",
    "Adapter le chapeau, le titre SEO, l'expression clé et la méta-description",
    "Corriger ce que signale l'analyse SEO",
    "Publier l'article",
)


@dataclass(frozen=True)
class TodoOrigin:
    """The Discord message a task is made from.

    ``text`` is quoted in the task; ``pictures`` (``name`` and ``url`` each) are copied for a
    system request; ``author_id`` (the author's Discord id) is named in its moderation post.
    """

    channel_id: str
    message_id: str
    author: str
    text: str | None = None
    pictures: tuple[dict, ...] = ()
    author_id: str | None = None


@dataclass(frozen=True)
class TodoDraft:
    """A task as an admin writes it: what, by when, in which steps, and who does it.

    ``template_id`` is the template its subtasks were proposed from, if any; ``project_id``
    the admins' project it serves, whose deadline moves to the task's day when it is later and
    ``move_deadline`` says so. ``in_channel``: posted in the admins' channel, always for a task
    of no project; ``after``: the tasks of its project it waits on.
    """

    title: str | None
    due_on: date | None = None
    steps: tuple[str, ...] = ()
    take: bool = False
    origin: TodoOrigin | None = None
    template_id: int | None = None
    project_id: int | None = None
    move_deadline: bool = False
    in_channel: bool = True
    after: tuple[int, ...] = ()


@dataclass(frozen=True)
class TodoReport:
    """A member's report, about to become a task.

    Attributes:
        title: What it is about.
        message: What the member wrote.
        reporter_id: Who reports.
        target_id: The person concerned, if any.
        target_role: That person's role in the game, if it is about one.
        facts: The context, a line each.
        links: Where the admins can look (see ``Todo.links``).
        origin: What it is about for the templates (one of ``TODO_ORIGINS``; None: the
            person concerned, else anything).
    """

    title: str
    message: str
    reporter_id: str
    target_id: str | None = None
    target_role: str | None = None
    facts: tuple[str, ...] = ()
    links: tuple[dict, ...] = ()
    origin: str | None = None


@dataclass(frozen=True)
class TodoReply:
    """What to answer the member's message: a text, the admin's GIF, or both."""

    text: str | None = None
    gif: bool = False


@dataclass(frozen=True)
class TodoEnding:
    """How a task is finished.

    Attributes:
        done_steps: Ids of the ticked subtasks, the others being unticked (None: as they are).
        force: Finish it with subtasks left (the log then says how many), or while it waits
            on an open task of its project.
        reply: The answer to the message it was made from, if any.
    """

    done_steps: Collection[int] | None = None
    force: bool = False
    reply: TodoReply | None = None


@dataclass(frozen=True)
class ProposedReply:
    """An admin's usual reply, the club's GIF standing in when they set nothing."""

    text: str | None
    gif_url: str | None
    gif: str | None


def discord_link(kind: str, *ids: str | None) -> tuple[dict, ...]:
    """A task's link to a channel, or to a message, of the club's server.

    Args:
        kind: What it leads to.
        *ids: The channel, then the message if it is one.

    Returns:
        The link, or nothing when an id is missing.
    """
    parts = [SettingsService().get("DISCORD_GUILD_ID"), *ids]
    if not all(parts):
        return ()
    return ({"kind": kind, "url": "https://discord.com/channels/" + "/".join(map(str, parts))},)


def report_title(reason: str | None) -> str:
    """A report's title, as the admins read it.

    Args:
        reason: Key of ``ALERT_REASONS``, if given.

    Returns:
        « Signalement : Absence sans prévenir », or « Signalement ».
    """
    label = ALERT_REASONS.get(reason or "")
    return f"Signalement : {label}" if label else "Signalement"


def _departure_link(user_id: str) -> dict:
    """The link to a member's games, which also tells whose departure a task is about."""
    return {"kind": "member_games", "url": f"/admin/users/{user_id}/games"}


def _member_page_link(user_id: str) -> dict:
    """The link to a member's admin page, which also tells whose request a task is about."""
    return {"kind": "member_page", "url": f"/admin/users/{user_id}/edit"}


def _departure_step(game: Game, user_id: str) -> str:
    """What is to be done of a game whose GM, or a player, left the server."""
    todo = "archiver, ou trouver un·e MJ" if game.gm_id == user_id else "libérer la place"
    if game.paused_at:
        todo += " (en pause)"
    room = TODO_STEP_MAX_LENGTH - len(todo) - len("«  » : ")
    name = game.name if len(game.name) <= room else game.name[: room - 1] + "…"
    return f"« {name} » : {todo}"


def todo_status(todo: Todo) -> str:
    """What a task is going through.

    Args:
        todo: The task.

    Returns:
        ``unassigned``, ``taken`` or ``done``.
    """
    if todo.done_at is not None:
        return TODO_DONE
    return TODO_TAKEN if todo.assignee_id else TODO_UNASSIGNED


def _asks_system(todo: Todo) -> bool:
    """Whether a task's button leads to the creation of a game system."""
    return todo.button is not None and todo.button["url"].startswith(TODO_SYSTEM_PAGE)


def asked_system(todo: Todo) -> dict | None:
    """The game system a task asks for, as its creation form proposes it.

    Args:
        todo: The task.

    Returns:
        ``name`` and ``reference_url``, each None when the request does not tell; None for a
        task that asks for no system.
    """
    if not _asks_system(todo):
        return None
    request = todo.body or todo.title
    return {
        "name": guess_system(request) or guess_system(todo.title),
        "reference_url": first_url(request),
    }


def due_reminder(todo: Todo, day: date) -> str | None:
    """Why an open task is to be recalled on a day, if it is.

    ``reminded_at`` is emptied when the deadline changes: it tells which of the
    deadline's two reminders went out.

    Args:
        todo: The task.
        day: The day, in Paris.

    Returns:
        ``soon`` (once, from two days before the deadline), ``late`` (once, past it),
        ``idle`` (no deadline, a week since the last change or reminder) or None.
    """
    reminded = to_local(todo.reminded_at).date() if todo.reminded_at else None
    if todo.due_on is None:
        changed = to_local(todo.changed_at).date()
        last = max(changed, reminded) if reminded else changed
        return TODO_REMINDER_IDLE if (day - last).days >= TODO_REMINDER_IDLE_DAYS else None
    if day > todo.due_on:
        return TODO_REMINDER_LATE if reminded is None or reminded <= todo.due_on else None
    near = (todo.due_on - day).days <= TODO_REMINDER_DAYS_BEFORE
    return TODO_REMINDER_SOON if near and reminded is None else None


def _optional(value: str | None, field: str, limit: int) -> str | None:
    """A text trimmed, None when empty; refused when too long."""
    cleaned = (value or "").strip()
    if len(cleaned) > limit:
        raise ValidationError(f"The {field} is too long.", field=field, details={"limit": limit})
    return cleaned or None


def _required(value: str | None, field: str, limit: int) -> str:
    """A text trimmed; refused when empty or too long."""
    cleaned = _optional(value, field, limit)
    if cleaned is None:
        raise ValidationError(f"The {field} is required.", field=field)
    return cleaned


def _too_many_steps() -> ValidationError:
    return ValidationError(
        "Too many subtasks.",
        field="steps",
        code="TODO_TOO_MANY_STEPS",
        details={"limit": TODO_MAX_STEPS},
    )


def _find_step(todo: Todo, step_id: int) -> TodoStep:
    """A subtask of a task, which must be one."""
    step = next((step for step in todo.steps if step.id == step_id), None)
    if step is None:
        raise NotFoundError("Subtask not found", resource_type="TodoStep", resource_id=step_id)
    return step


def _log(todo: Todo, actor_id: str | None, action: str, detail: str | None = None) -> None:
    """Log a change: the task is no longer idle."""
    todo.logs.append(TodoLog(user_id=actor_id, action=action, detail=detail))
    todo.changed_at = now_utc()


def _set_step(todo: Todo, step: TodoStep, actor_id: str, done: bool) -> None:
    """Tick or untick a subtask, logged if it changes."""
    if step.done != done:
        step.done = done
        action = TODO_LOG_STEP_CHECKED if done else TODO_LOG_STEP_UNCHECKED
        _log(todo, actor_id, action, step.label)


def _set_steps(todo: Todo, actor_id: str, done_steps: Collection[int]) -> None:
    """Tick these subtasks and untick the others."""
    for step in todo.steps:
        _set_step(todo, step, actor_id, step.id in done_steps)


def _gif_url(value: str | None) -> str | None:
    """A GIF's https address, None when empty."""
    url = _optional(value, "gif_url", TODO_REPLY_GIF_MAX_LENGTH)
    if url is None:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        parts = urlsplit("")
    if parts.scheme != "https" or not parts.netloc or any(char.isspace() for char in url):
        raise ValidationError("The GIF needs an https address.", field="gif_url")
    return url


class TodoService:
    """Create, take, comment, finish and recall the admins' tasks."""

    def __init__(self, repository=None, outbox=None):
        self.repo = repository or TodoRepository()
        self.replies = TodoReplyRepository()
        self.recaps = TodoRecapRepository()
        self.outbox = outbox or DiscordOutboxService()
        self.templates = TodoTemplateService()

    # -- Reads ----------------------------------------------------------------

    def get(self, todo_id: int) -> Todo:
        """A task with its people, subtasks and log.

        Args:
            todo_id: The task.

        Returns:
            The task.

        Raises:
            NotFoundError: If it does not exist.
        """
        return self._found(self.repo.get_detailed(todo_id), todo_id)

    def list_paginated(self, filters: TodoFilters, page: int, per_page: int) -> Pagination:
        """A page of tasks.

        Args:
            filters: Which tasks.
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of tasks.
        """
        return self.repo.list_filtered(filters, page, per_page)

    def counts(self, user_id: str) -> dict:
        """How many tasks each list holds, and who finished how many.

        Args:
            user_id: The admin looking at them.

        Returns:
            A count per view, ``reports`` (open ones) and ``finishers``
            (``(user, count)`` pairs).
        """
        return {**self.repo.counts(user_id), "finishers": self.repo.finishers()}

    def by_message(self, message_id: str) -> Todo | None:
        """The task made from a Discord message, open or finished.

        Args:
            message_id: The message.

        Returns:
            The task, or None.
        """
        return self.repo.by_origin(message_id)

    # -- The admins' usual replies --------------------------------------------

    def proposed_reply(self, user_id: str) -> ProposedReply:
        """What an admin usually answers.

        Args:
            user_id: The admin.

        Returns:
            Their text and GIF, and the GIF to send: the club's when both are empty.
        """
        saved = self.replies.get_by_id(user_id)
        text, gif_url = (saved.text, saved.gif_url) if saved else (None, None)
        return ProposedReply(text, gif_url, gif_url or (None if text else TODO_CLUB_GIF))

    def save_reply(self, user_id: str, text: str | None, gif_url: str | None) -> ProposedReply:
        """Set what an admin usually answers.

        Args:
            user_id: The admin.
            text: Their message, or nothing.
            gif_url: Their GIF's https address, or nothing.

        Returns:
            Their reply, as it will be proposed.

        Raises:
            ValidationError: A text too long, or a bad address (``details.field``).
        """
        text = _optional(text, "text", TODO_REPLY_MAX_LENGTH)
        gif_url = _gif_url(gif_url)
        saved = self.replies.get_by_id(user_id)
        if saved is None:
            saved = self.replies.add(TodoReplySetting(user_id=user_id))
        saved.text, saved.gif_url = text, gif_url
        db.session.commit()
        return self.proposed_reply(user_id)

    # -- Writes ---------------------------------------------------------------

    def create(self, draft: TodoDraft, actor_id: str) -> Todo:
        """Create a task and post it in the admins' channel (a project's, if asked).

        Args:
            draft: The task as written; its empty subtasks are ignored.
            actor_id: The admin creating it.

        Returns:
            The task.

        Raises:
            ValidationError: A missing title, a text too long (``details.field``) or too many
                subtasks (``TODO_TOO_MANY_STEPS``).
            TodoStateError: ``TODO_MESSAGE_KNOWN``: its message already is a task
                (``details.id``).
            NotFoundError: Its project does not exist.
            ProjectStateError: ``PROJECT_CLOSED``: its project has ended;
                ``TASK_AFTER_DEADLINE``: it is due after its project's deadline.
            ValidationError: ``TODO_BLOCKER_INVALID``: it waits on a task not of its project.
            TodoStateError: ``TASK_BEFORE_BLOCKER``: it is due before a task it waits on.
        """
        labels = [label for label in draft.steps if label.strip()]
        if len(labels) > TODO_MAX_STEPS:
            raise _too_many_steps()
        todo = Todo(
            title=_required(draft.title, "title", TODO_TITLE_MAX_LENGTH),
            due_on=draft.due_on,
            button=self.templates.kept_button(draft.template_id, labels),
            created_by_id=actor_id,
            source=TODO_SOURCE_MESSAGE if draft.origin else TODO_SOURCE_MANUAL,
            in_channel=draft.in_channel or draft.project_id is None,
            steps=[
                TodoStep(label=_required(label, "steps", TODO_STEP_MAX_LENGTH)) for label in labels
            ],
        )
        if draft.origin:
            self._set_origin(todo, draft.origin)
        if draft.project_id is not None:
            ProjectService(outbox=self.outbox).link_task(
                todo, draft.project_id, actor_id, draft.move_deadline
            )
        _log(todo, actor_id, TODO_LOG_CREATED)
        if draft.after:
            with db.session.no_autoflush:  # the task is flushed below, its refusals caught
                self._set_after(todo, actor_id, draft.after)
                check_day(todo, todo.due_on)
        if draft.take:
            todo.assignee_id = actor_id
            _log(todo, actor_id, TODO_LOG_TAKEN)
        try:
            self.repo.add(todo)
        except IntegrityError:  # two admins at once, or an account just deleted
            db.session.rollback()
            if draft.origin:
                self._check_new(draft.origin)
            raise
        self._mark_origin(todo)
        if todo.pictures:
            self.outbox.enqueue(KEEP_TODO_PICTURES_TASK, {"todo_id": todo.id})
        return self._save(todo)

    def add_report(self, report: TodoReport) -> Todo:
        """Make a task of a member's report, in the caller's transaction (no commit).

        Args:
            report: The report.

        Returns:
            The task, its message queued.
        """
        lines = list(report.facts)
        links = list(report.links)
        if report.target_id:
            target = db.session.get(User, report.target_id)
            name = target.name if target else f"{FORMER_MEMBER_NAME} ({report.target_id})"
            role = f" ({report.target_role})" if report.target_role else ""
            lines.insert(0, f"Personne concernée : {name}{role}")
            if target:
                url = f"/admin/infractions/user/{target.id}"
                links.append({"kind": "member", "url": url})
        origin = report.origin or (
            TODO_ORIGIN_REPORT_PERSON if report.target_id else TODO_ORIGIN_REPORT_OTHER
        )
        template = self.templates.match(origin, f"{report.title}\n{report.message}")
        steps = [TODO_REPORT_STEP, *(template.steps if template else [])]
        todo = Todo(
            title=report.title[:TODO_TITLE_MAX_LENGTH],
            body="\n\n".join(part for part in (report.message, "\n".join(lines)) if part),
            button=button_of(template),
            source=TODO_SOURCE_REPORT,
            links=links,
            created_by_id=report.reporter_id,
            steps=[TodoStep(label=label) for label in dict.fromkeys(steps)],
        )
        _log(todo, report.reporter_id, TODO_LOG_REPORTED)
        return self._add(todo)

    def report(self, report: TodoReport) -> Todo:
        """Make a task of a member's report.

        Args:
            report: The report.

        Returns:
            The task.
        """
        todo = self.add_report(report)
        db.session.commit()
        logger.info(f"Todo {todo.id}: reported by {report.reporter_id}")
        return todo

    def add_alert(self, count: int, body: str) -> Todo:
        """Tell the admins about failed Discord tasks, in the caller's transaction (no commit).

        A single open task counts them: it is brought up to date until it is finished.

        Args:
            count: How many failed.
            body: What to do, and the last failure.

        Returns:
            The task, its message queued.
        """
        todo = self.repo.open_alert() or Todo(
            source=TODO_SOURCE_SYSTEM,
            links=[{"kind": "discord_tasks", "url": "/admin/discord/tasks/?status=failed"}],
        )
        plural = "s" if count > 1 else ""
        todo.title = f"{count} tâche{plural} Discord en échec"
        todo.body = body
        _log(todo, None, TODO_LOG_ALERTED, str(count))
        return self._add(todo)

    def add_departure(self, user_id: str, name: str, games: list[Game]) -> Todo:
        """Tell the admins that someone with games under way left the server (no commit).

        One open task per person: leaving again after a return is added to its log.

        Args:
            user_id: Who left.
            name: Their name.
            games: The open and closed games they run or play in.

        Returns:
            The task, its message queued.
        """
        todo = self._open_departure(user_id)
        if todo is None:
            runs = any(game.gm_id == user_id for game in games)
            title = f"Départ du serveur ({'MJ' if runs else 'joueur·euse'}) : {name}"
            left = len(games) - TODO_MAX_STEPS
            todo = Todo(
                title=title[:TODO_TITLE_MAX_LENGTH],
                body=f"Et {left} autre(s) partie(s)." if left > 0 else None,
                source=TODO_SOURCE_DEPARTURE,
                links=[_departure_link(user_id)],
                steps=[
                    TodoStep(label=_departure_step(game, user_id))
                    for game in games[:TODO_MAX_STEPS]
                ],
            )
        _log(todo, None, TODO_LOG_DEPARTED)
        return self._add(todo)

    def add_return(self, user_id: str) -> Todo | None:
        """Note on the open task of someone's departure that they are back (no commit).

        Args:
            user_id: Who is back.

        Returns:
            The task, its message queued; None without one.
        """
        todo = self._open_departure(user_id)
        if todo is None:
            return None
        _log(todo, None, TODO_LOG_RETURNED)
        return self._add(todo)

    def add_age_check(self, names: list[str]) -> Todo | None:
        """Ask the admins whether the members long in 15-17 turned 18 (no commit).

        At most one task a year, and none while the last one is open.

        Args:
            names: The members, a subtask each.

        Returns:
            The task, its message queued; None when it is too early for one.
        """
        if self.repo.has_age_check_since(now_utc() - AGE_BRACKET_RECHECK):
            return None
        body = (
            "Ces membres sont dans la tranche 15-17 ans depuis plus d'un an. Demandez-leur "
            "en message privé si c'est toujours le cas, puis lancez `/accueillir` avec leur "
            "tranche : passer à 18 ans et plus ferme le « téléphone rouge »."
        )
        left = len(names) - TODO_MAX_STEPS
        if left > 0:
            body += f" Il en reste {left} autre(s), non listé(s) ici."
        todo = Todo(
            title="Tranches d'âge à vérifier (15-17 ans)",
            body=body,
            source=TODO_SOURCE_AGE,
            steps=[TodoStep(label=name[:TODO_STEP_MAX_LENGTH]) for name in names[:TODO_MAX_STEPS]],
        )
        _log(todo, None, TODO_LOG_CREATED)
        return self._add(todo)

    def _open_departure(self, user_id: str) -> Todo | None:
        """The open task of someone's departure, locked until the commit."""
        link = _departure_link(user_id)
        departures = self.repo.open_from(TODO_SOURCE_DEPARTURE)
        return next((todo for todo in departures if link in todo.links), None)

    def open_age_request(self, user_id: str) -> Todo | None:
        """The open task of a member entering or leaving 15-17, locked until the commit.

        Args:
            user_id: The member.

        Returns:
            The task, or None.
        """
        link = _member_page_link(user_id)
        requests = self.repo.open_from(TODO_SOURCE_AGE_REQUEST)
        return next((todo for todo in requests if link in todo.links), None)

    def add_age_request(self, user: User, bracket: str) -> Todo:
        """Ask the admins to check a member entering or leaving 15-17 (no commit).

        Args:
            user: The member.
            bracket: What they say: 15-17, or 18 and over.

        Returns:
            The task, its message queued.
        """
        known = AGE_BRACKET_LABELS.get(user.age_bracket or "", "non renseignée")
        asked = AGE_BRACKET_LABELS[bracket]
        if bracket == AGE_BRACKET_MINOR:
            check = (
                "Vérifiez d'abord : quelqu'un pourrait se dire mineur·e pour voir qui l'est "
                "dans le « téléphone rouge ». L'enregistrer lui ouvre ce salon."
            )
        else:
            check = "L'enregistrer lui ferme le « téléphone rouge »."
        todo = Todo(
            title=f"Se déclare dans la tranche {asked} : {user.name}"[:TODO_TITLE_MAX_LENGTH],
            body=(
                f"Tranche enregistrée : {known}. Rien ne change sans votre accord.\n\n{check}\n\n"
                f"D'accord : enregistrez « {asked} » sur sa fiche, cette tâche se termine alors "
                "seule. Sinon, terminez-la sans rien enregistrer."
            ),
            source=TODO_SOURCE_AGE_REQUEST,
            links=[_member_page_link(user.id)],
            created_by_id=user.id,
        )
        _log(todo, user.id, TODO_LOG_CREATED)
        return self._add(todo)

    def finish_age_request(self, user_id: str, actor_id: str) -> None:
        """Finish a member's request, if any: the staff recorded their bracket (no commit).

        Args:
            user_id: The member.
            actor_id: Who recorded it.
        """
        todo = self.open_age_request(user_id)
        if todo:
            # A host may run the command before their first login.
            self._close(todo, actor_id if db.session.get(User, actor_id) else None)

    def gm_request_of(self, user_id: str) -> Todo | None:
        """A member's open request for the GM role, locked until the commit.

        Args:
            user_id: The member.

        Returns:
            The task, or None.
        """
        requests = self.repo.open_from(TODO_SOURCE_GM_ROLE)
        return next((todo for todo in requests if todo.created_by_id == user_id), None)

    def open_gm_request(self, todo_id: int) -> Todo:
        """A request for the GM role by its task, locked until the commit.

        Args:
            todo_id: The task.

        Returns:
            The task, open, whose author still has an account.

        Raises:
            NotFoundError: If the task does not exist.
            TodoStateError: ``TODO_DONE``, or ``TODO_NO_GM_ROLE``.
        """
        todo = self._open(todo_id)
        if not asks_gm_role(todo):
            raise TodoStateError("This task asks for no GM role.", code="TODO_NO_GM_ROLE")
        return todo

    def add_gm_request(self, user: User) -> Todo:
        """Ask the admins for the GM role, for a member (no commit).

        Args:
            user: The member.

        Returns:
            The task, its message queued.
        """
        todo = Todo(
            title=f"Demande le rôle MJ : {user.name}"[:TODO_TITLE_MAX_LENGTH],
            body=(
                "« Donner le rôle » le donne et termine la tâche. Pour refuser, terminez-la "
                "sans le donner, et prévenez la personne : le bot ne lui écrit pas."
            ),
            source=TODO_SOURCE_GM_ROLE,
            links=[_member_page_link(user.id)],
            created_by_id=user.id,
        )
        _log(todo, user.id, TODO_LOG_CREATED)
        return self._add(todo)

    def add_news_review(self, post: Post) -> Todo:
        """Ask the admins to proofread the monthly news' draft (no commit).

        Args:
            post: The draft, its id known.

        Returns:
            The task, its message queued.
        """
        todo = Todo(
            title=f"Relire : {post.title}"[:TODO_TITLE_MAX_LENGTH],
            body=(
                "Le brouillon des actualités du mois est prêt. Il n'est jamais publié tout seul : "
                "relisez-le, complétez-le, puis publiez-le."
            ),
            source=TODO_SOURCE_NEWS,
            button={"label": "Ouvrir le brouillon", "url": f"/admin/site/posts/{post.id}/edit"},
            steps=[TodoStep(label=label) for label in _NEWS_STEPS],
        )
        _log(todo, None, TODO_LOG_CREATED)
        return self._add(todo)

    def finish_gm_request(self, todo: Todo, actor_id: str) -> None:
        """Finish a request for the GM role: it is given (no commit).

        Args:
            todo: The open task.
            actor_id: Who gave it.
        """
        _log(todo, actor_id, TODO_LOG_GM_ROLE_GIVEN)
        self._close(todo, actor_id)

    def open_moderation_post(self, todo_id: int, actor_id: str) -> Todo:
        """Open a post of the moderation forum about the member a task is about.

        The outbox opens it, then adds its link to the task.

        Args:
            todo_id: The task, made from a member's message or a report.
            actor_id: The admin asking for it.

        Returns:
            The task.

        Raises:
            NotFoundError: If the task does not exist.
            TodoStateError: ``TODO_DONE``; ``TODO_NO_MODERATION`` (not about a member, or its
                post is already asked for); ``TODO_NO_FORUM`` (no forum configured).
        """
        todo = self._open(todo_id)
        if not can_open_moderation_post(todo):
            raise TodoStateError("This task opens no moderation post.", code="TODO_NO_MODERATION")
        if not SettingsService().get("MODERATION_FORUM_ID"):
            raise TodoStateError("No moderation forum is configured.", code="TODO_NO_FORUM")
        _log(todo, actor_id, TODO_LOG_MODERATION_POST)
        self.outbox.enqueue(OPEN_MODERATION_POST_TASK, {"todo_id": todo.id})
        return self._save(todo)

    def update(self, todo_id: int, actor_id: str, changes: dict) -> Todo:
        """Change an open task's title or deadline, or whether a project's is in the channel.

        A project's task stays within its project's deadline, unless that deadline moves.

        Args:
            todo_id: The task.
            actor_id: The admin.
            changes: Any of ``title`` and ``due_on`` (None removes the deadline),
                ``move_deadline``: move its project's deadline to a later day,
                ``in_channel`` (ignored for a task of no project, always there) and
                ``after``: the ids of the tasks of its project it waits on.

        Returns:
            The task.

        Raises:
            NotFoundError: If it does not exist.
            TodoStateError: ``TODO_DONE``.
            ProjectStateError: ``TASK_AFTER_DEADLINE``: due after its open project's deadline
                (``details.due_on``).
            ValidationError: A missing title, or one too long (``details.field``);
                ``TODO_BLOCKER_INVALID`` or ``TODO_DEPENDENCY_CYCLE`` (``set_blockers``).
            TodoStateError: ``TASK_BEFORE_BLOCKER`` or ``TASK_AFTER_DEPENDENT``
                (``check_day``).
        """
        todo = self._open(todo_id)
        title = _required(changes.get("title", todo.title), "title", TODO_TITLE_MAX_LENGTH)
        if title != todo.title:
            todo.title = title
            _log(todo, actor_id, TODO_LOG_EDITED)
        moved = "after" in changes and self._set_after(todo, actor_id, changes["after"])
        due_on = changes.get("due_on", todo.due_on)
        if moved or due_on != todo.due_on:
            check_day(todo, due_on)
        if due_on != todo.due_on:
            self._fit_project(todo, actor_id, due_on, changes.get("move_deadline", False))
            todo.due_on = due_on
            todo.reminded_at = None
            if due_on:
                _log(todo, actor_id, TODO_LOG_DUE_SET, due_on.isoformat())
            else:
                _log(todo, actor_id, TODO_LOG_DUE_REMOVED)
        in_channel = changes.get("in_channel", todo.in_channel) or todo.project_id is None
        if in_channel != todo.in_channel:
            todo.in_channel = in_channel
            _log(todo, actor_id, TODO_LOG_POSTED if in_channel else TODO_LOG_UNPOSTED)
        return self._save(todo)

    def take(self, todo_id: int, actor_id: str, *, take_over: bool = False) -> Todo:
        """Take a task (nothing changes when it is already theirs).

        Args:
            todo_id: The task.
            actor_id: The admin taking it.
            take_over: Take it even from another admin.

        Returns:
            The task.

        Raises:
            NotFoundError: If it does not exist.
            TodoStateError: ``TODO_DONE``, or ``TODO_ALREADY_TAKEN`` by another admin.
        """
        todo = self._open(todo_id)
        if todo.assignee_id != actor_id:
            if todo.assignee_id and not take_over:
                raise TodoStateError("Another admin took this task.", code="TODO_ALREADY_TAKEN")
            untaken, todo.assignee_id = not todo.assignee_id, actor_id
            _log(todo, actor_id, TODO_LOG_TAKEN)
            if untaken:
                self._mark_origin(todo)
        return self._save(todo)

    def release(self, todo_id: int, actor_id: str) -> Todo:
        """Give a task back: it is to be taken again.

        Args:
            todo_id: The task.
            actor_id: The admin who took it.

        Returns:
            The task.

        Raises:
            NotFoundError: If it does not exist.
            TodoStateError: ``TODO_DONE``, or ``TODO_NOT_YOURS``.
        """
        todo = self._open(todo_id)
        if todo.assignee_id != actor_id:
            raise TodoStateError("This task is not yours to give back.", code="TODO_NOT_YOURS")
        todo.assignee_id = None
        _log(todo, actor_id, TODO_LOG_RELEASED)
        self._mark_origin(todo)
        return self._save(todo)

    def finish(self, todo_id: int, actor_id: str, ending: TodoEnding | None = None) -> Todo:
        """Finish a task; its message leaves the channel.

        Args:
            todo_id: The task.
            actor_id: The admin (a task nobody took becomes theirs).
            ending: The subtasks' state, and the reply to the member's message (ignored
                when there is none, or once it was answered).

        Returns:
            The task.

        Raises:
            NotFoundError: If it does not exist.
            TodoStateError: ``TODO_DONE``, ``TODO_STEPS_LEFT`` (``details.count``), or
                ``TODO_BLOCKED``: it waits on open tasks (``details.titles``).
            ValidationError: A reply too long.
        """
        ending = ending or TodoEnding()
        todo = self._open(todo_id)
        reply = self._reply(todo, actor_id, ending.reply)
        if ending.done_steps is not None:
            _set_steps(todo, actor_id, ending.done_steps)
        left = sum(not step.done for step in todo.steps)
        self._check_finishable(todo, left, ending.force)
        if todo.assignee_id is None:
            todo.assignee_id = actor_id
            self._mark_origin(todo)
        if reply:
            todo.reply = reply
            _log(todo, actor_id, TODO_LOG_REPLIED)
            self.outbox.enqueue(REPLY_TODO_TASK, {"todo_id": todo.id})
        todo.done_at = now_utc()
        todo.done_by_id = actor_id
        todo.pictures = []
        _log(todo, actor_id, TODO_LOG_FINISHED, str(left) if left else None)
        if todo.project is not None:
            log_change(todo.project, actor_id, PROJECT_LOG_TASK_DONE, todo.title)
            ProjectService(outbox=self.outbox).announce(todo.project)
        for released in released_by(todo):
            _log(released, actor_id, TODO_LOG_UNBLOCKED, todo.title)
            self._add(released)
        return self._save(todo)

    def close_for_project(self, todo: Todo, actor_id: str) -> None:
        """Finish an open task of a project the admin finishes, subtasks left or not, in the
        caller's transaction (no commit; the project's log is the caller's).

        Args:
            todo: The task.
            actor_id: The admin (a task nobody took becomes theirs).
        """
        todo.pictures = []
        self._close(todo, actor_id)

    def reopen(self, todo_id: int, actor_id: str) -> Todo:
        """Reopen a finished task, taken by who reopens it; its message comes back.

        Args:
            todo_id: The task.
            actor_id: The admin.

        Returns:
            The task.

        Raises:
            NotFoundError: If it does not exist.
            TodoStateError: ``TODO_NOT_DONE``.
        """
        todo = self._locked(todo_id)
        if todo.done_at is None:
            raise TodoStateError("This task is not finished.", code="TODO_NOT_DONE")
        todo.done_at = None
        todo.done_by_id = None
        todo.reminded_at = None
        todo.assignee_id = actor_id
        _log(todo, actor_id, TODO_LOG_REOPENED)
        for dependent in todo.dependents:
            if dependent.done_at is None:  # waiting again: its message leaves the channel
                self.outbox.enqueue(SYNC_TODO_MESSAGE_TASK, {"todo_id": dependent.id})
        return self._save(todo)

    def comment(self, todo_id: int, actor_id: str, message: str | None) -> Todo:
        """Comment a task, taken or not, finished or not.

        Args:
            todo_id: The task.
            actor_id: The admin.
            message: The comment.

        Returns:
            The task.

        Raises:
            NotFoundError: If it does not exist.
            ValidationError: An empty or too long comment.
        """
        text = _required(message, "message", TODO_COMMENT_MAX_LENGTH)
        todo = self._locked(todo_id)
        _log(todo, actor_id, TODO_LOG_COMMENTED, text)
        return self._save(todo)

    def add_step(self, todo_id: int, actor_id: str, label: str | None) -> Todo:
        """Add a subtask to an open task.

        Args:
            todo_id: The task.
            actor_id: The admin.
            label: What is to be done.

        Returns:
            The task.

        Raises:
            NotFoundError: If the task does not exist.
            TodoStateError: ``TODO_DONE``.
            ValidationError: An empty or too long label, or ``TODO_TOO_MANY_STEPS``.
        """
        cleaned = _required(label, "label", TODO_STEP_MAX_LENGTH)
        todo = self._open(todo_id)
        if len(todo.steps) >= TODO_MAX_STEPS:
            raise _too_many_steps()
        todo.steps.append(TodoStep(label=cleaned))
        _log(todo, actor_id, TODO_LOG_STEP_ADDED, cleaned)
        return self._save(todo)

    def remove_step(self, todo_id: int, step_id: int, actor_id: str) -> Todo:
        """Remove a subtask of an open task.

        Args:
            todo_id: The task.
            step_id: The subtask.
            actor_id: The admin.

        Returns:
            The task.

        Raises:
            NotFoundError: If the task or the subtask does not exist.
            TodoStateError: ``TODO_DONE``.
        """
        todo = self._open(todo_id)
        step = _find_step(todo, step_id)
        _log(todo, actor_id, TODO_LOG_STEP_REMOVED, step.label)
        todo.steps.remove(step)
        return self._save(todo)

    def set_step(self, todo_id: int, step_id: int, actor_id: str, done: bool) -> Todo:
        """Tick or untick a subtask of an open task.

        Args:
            todo_id: The task.
            step_id: The subtask.
            actor_id: The admin.
            done: Whether it is done.

        Returns:
            The task.

        Raises:
            NotFoundError: If the task or the subtask does not exist.
            TodoStateError: ``TODO_DONE``.
        """
        todo = self._open(todo_id)
        _set_step(todo, _find_step(todo, step_id), actor_id, done)
        return self._save(todo)

    def rename_step(self, todo_id: int, step_id: int, actor_id: str, label: str | None) -> Todo:
        """Reword a subtask of an open task.

        A correction, kept out of the log: the task is not made less idle by it.

        Args:
            todo_id: The task.
            step_id: The subtask.
            actor_id: The admin.
            label: Its new wording.

        Returns:
            The task.

        Raises:
            NotFoundError: If the task or the subtask does not exist.
            TodoStateError: ``TODO_DONE``.
            ValidationError: An empty or too long label.
        """
        cleaned = _required(label, "label", TODO_STEP_MAX_LENGTH)
        todo = self._open(todo_id)
        step = _find_step(todo, step_id)
        if step.label != cleaned:
            step.label = cleaned
            self._add(todo)
        db.session.commit()
        logger.info(f"Todo {todo.id}: subtask {step.id} reworded by {actor_id}")
        return todo

    def set_steps(self, todo_id: int, actor_id: str, done_steps: Collection[int]) -> Todo:
        """Tick an open task's subtasks at once, the others being unticked.

        Args:
            todo_id: The task.
            actor_id: The admin.
            done_steps: Ids of the ticked ones.

        Returns:
            The task.

        Raises:
            NotFoundError: If the task does not exist.
            TodoStateError: ``TODO_DONE``.
        """
        todo = self._open(todo_id)
        _set_steps(todo, actor_id, done_steps)
        return self._save(todo)

    def system_created(self, todo_id: int, actor_id: str, system_id: int) -> Todo:
        """Tell an open task that the game system it asks for now exists.

        The subtask named as its button is ticked, the button goes and a link leads to the
        system.

        Args:
            todo_id: The task.
            actor_id: The admin who created the system.
            system_id: The system.

        Returns:
            The task.

        Raises:
            NotFoundError: If the task or the system does not exist.
            TodoStateError: ``TODO_DONE``, or ``TODO_NO_SYSTEM`` (it asks for none, or was told).
        """
        system = SystemService().get_by_id(system_id)
        todo = self._open(todo_id)
        if not _asks_system(todo):
            raise TodoStateError("This task asks for no system.", code="TODO_NO_SYSTEM")
        label, todo.button = normalize(todo.button["label"]), None
        todo.pictures = []
        todo.links = [*todo.links, {"kind": "system", "url": f"/admin/systems/{system.id}/edit"}]
        _log(todo, actor_id, TODO_LOG_SYSTEM_CREATED, system.name)
        for step in todo.steps:
            if normalize(step.label) == label:
                _set_step(todo, step, actor_id, True)
        return self._save(todo)

    def pictures(self, todo_id: int) -> list[TodoPicture]:
        """The pictures of the message a system request was made from.

        Args:
            todo_id: The task.

        Returns:
            Those copied so far; none once the system exists or the task is finished.

        Raises:
            NotFoundError: If the task does not exist.
        """
        return [picture for picture in self.get(todo_id).pictures if picture.preview]

    def keep_picture(self, todo_id: int, picture_id: int, actor_id: str) -> Media:
        """Add a picture of a task's message to the media library.

        Args:
            todo_id: The task.
            picture_id: The picture.
            actor_id: The admin choosing it.

        Returns:
            The media, marked decorative: an icon stands next to its system's name.

        Raises:
            NotFoundError: If the task or the picture does not exist.
            ValidationError: If the media library refuses it (``details.field``: ``file``).
        """
        found = next((each for each in self.pictures(todo_id) if each.id == picture_id), None)
        if found is None:
            raise NotFoundError(
                "Picture not found", resource_type="TodoPicture", resource_id=picture_id
            )
        return MediaService().upload(found.content, found.name, {"is_decorative": True}, actor_id)

    # -- Reminders (scheduler) ------------------------------------------------

    def remind_due(self) -> int:
        """Queue the day's reminders (a second run the same day queues none).

        A project's task past its day is also written in its project's log; one kept out of
        the admins' channel is recalled in the project's post, and never for being idle; one
        waiting on an open task is not recalled.

        Returns:
            Number of tasks recalled.
        """
        day, reminded = today(), 0
        for todo in self.repo.all_open():
            paused = todo.project is not None and todo.project.status == PROJECT_PAUSED
            if paused or is_blocked(todo):
                continue
            reason = due_reminder(todo, day)
            if reason is None or (reason == TODO_REMINDER_IDLE and not todo.in_channel):
                continue
            todo.reminded_at = now_utc()
            # Not a change: ``changed_at`` stays, so the next one still says how long it is.
            todo.logs.append(TodoLog(action=TODO_LOG_REMINDED, detail=reason))
            if reason == TODO_REMINDER_LATE and todo.project is not None:
                log_change(todo.project, None, PROJECT_LOG_TASK_LATE, todo.title)
            where = REMIND_TODO_TASK if todo.in_channel else REMIND_PROJECT_STEP_TASK
            self.outbox.enqueue(where, {"todo_id": todo.id})
            reminded += 1
        db.session.commit()
        return reminded

    # -- Retention (scheduler) -------------------------------------------------

    def prune(self) -> int:
        """Delete the tasks finished over a year ago, counted in the monthly recap.

        Returns:
            Number of tasks deleted.
        """
        old = self.repo.finished_before(now_utc() - timedelta(days=TODO_RETENTION_DAYS))
        counts = Counter(
            (to_local(todo.done_at).date().replace(day=1), todo.source, todo.done_by_id)
            for todo in old
        )
        for (month, source, user_id), count in counts.items():
            recap = TodoRecap(month=month, source=source, user_id=user_id, count=0)
            recap = self.recaps.find(recap) or self.recaps.add(recap)
            recap.count += count
        for todo in old:
            self.repo.delete(todo)
        db.session.commit()
        return len(old)

    # -- Helpers --------------------------------------------------------------

    def _check_new(self, origin: TodoOrigin) -> None:
        """Refuse a message that already is a task."""
        known = self.repo.by_origin(origin.message_id)
        if known:
            raise TodoStateError(
                "This message already is a task.",
                code="TODO_MESSAGE_KNOWN",
                details={"id": known.id},
            )

    def _set_origin(self, todo: Todo, origin: TodoOrigin) -> None:
        """Keep the message a new task is made from."""
        self._check_new(origin)
        todo.origin_channel_id = origin.channel_id
        todo.origin_message_id = origin.message_id
        todo.origin_author = origin.author
        todo.origin_author_id = origin.author_id
        todo.body = (origin.text or "")[:TODO_BODY_MAX_LENGTH] or None
        if _asks_system(todo):
            todo.pictures = [
                TodoPicture(name=picture["name"], url=picture["url"])
                for picture in origin.pictures[:TODO_MAX_PICTURES]
            ]
        todo.links = list(discord_link("message", origin.channel_id, origin.message_id))

    def _mark_origin(self, todo: Todo) -> None:
        """Queue the marks telling a member their request is noted, and whether someone has it."""
        if todo.origin_message_id:
            self.outbox.enqueue(MARK_TODO_ORIGIN_TASK, {"todo_id": todo.id})

    def _reply(self, todo: Todo, actor_id: str, reply: TodoReply | None) -> dict | None:
        """The reply to send, None when there is nothing to say or to answer."""
        if reply is None or not can_reply(todo):
            return None
        text = _optional(reply.text, "text", TODO_REPLY_MAX_LENGTH)
        gif = self.proposed_reply(actor_id).gif if reply.gif else None
        return {"text": text, "gif": gif} if text or gif else None

    def _set_after(self, todo: Todo, actor_id: str, ids: Collection[int]) -> bool:
        """Make a project's task wait on these tasks of its project, logged if it changes."""
        found = self.repo.by_ids(list(ids))
        if len(found) != len(set(ids)):
            raise NotFoundError("Todo not found", resource_type="Todo")
        if not set_blockers(todo, found):
            return False
        titles = "\n".join(blocker.title for blocker in todo.blockers)
        _log(todo, actor_id, TODO_LOG_AFTER_SET, titles or None)
        return True

    @staticmethod
    def _check_finishable(todo: Todo, left: int, force: bool) -> None:
        """Refuse to finish a task with subtasks left, or still waiting, unless forced."""
        if force:
            return
        if left:
            db.session.rollback()
            raise TodoStateError(
                "Some subtasks are not done.", code="TODO_STEPS_LEFT", details={"count": left}
            )
        waiting = [blocker.title for blocker in open_blockers(todo)]
        if waiting:
            db.session.rollback()
            raise TodoStateError(
                "The task waits on open tasks.", code="TODO_BLOCKED", details={"titles": waiting}
            )

    def _fit_project(
        self, todo: Todo, actor_id: str, due_on: date | None, move_deadline: bool
    ) -> None:
        """Keep a task of an open project within its deadline (``ProjectService.fit_task``)."""
        if todo.project_id is None:
            return
        projects = ProjectService(outbox=self.outbox)
        project = projects.repo.get_locked(todo.project_id)
        if project is not None and not is_closed(project):
            projects.fit_task(project, actor_id, due_on, move_deadline)

    @staticmethod
    def _found(todo: Todo | None, todo_id: int) -> Todo:
        if todo is None:
            raise NotFoundError("Todo not found", resource_type="Todo", resource_id=todo_id)
        return todo

    def _locked(self, todo_id: int) -> Todo:
        """The task, locked until the commit."""
        return self._found(self.repo.get_locked(todo_id), todo_id)

    def _open(self, todo_id: int) -> Todo:
        """The task, locked until the commit; refused once finished."""
        todo = self._locked(todo_id)
        if todo.done_at is not None:
            raise TodoStateError("This task is finished.", code="TODO_DONE")
        return todo

    def _close(self, todo: Todo, actor_id: str | None) -> None:
        """Finish a task its answer ends by itself (no commit)."""
        todo.assignee_id = todo.assignee_id or actor_id
        todo.done_at, todo.done_by_id = now_utc(), actor_id
        _log(todo, actor_id, TODO_LOG_FINISHED)
        self._add(todo)

    def _add(self, todo: Todo) -> Todo:
        """Flush a task, the update of its message queued with it (no commit)."""
        self.repo.add(todo)
        self.outbox.enqueue(SYNC_TODO_MESSAGE_TASK, {"todo_id": todo.id})
        return todo

    def _save(self, todo: Todo) -> Todo:
        """Commit a task, the update of its message queued with it."""
        self._add(todo)
        db.session.commit()
        last = todo.logs[-1]
        logger.info(f"Todo {todo.id}: {last.action} by {last.user_id}")
        return todo
