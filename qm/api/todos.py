"""The admins' todo (admins only, comments included: no permission grants it).

Each write answers with the task as it now is. Its message in the admins' Discord
channel follows through the outbox.
"""

from base64 import b64encode
from dataclasses import asdict

from flask import Blueprint, g, jsonify, request

from config.constants import TODO_SOURCES, TODO_VIEW_OPEN, TODO_VIEWS
from core.exceptions import ValidationError
from core.models import Todo, TodoLog
from core.repositories.todo import TodoFilters
from core.services.gm_role import GmRoleService
from core.services.todo import (
    TodoDraft,
    TodoEnding,
    TodoReply,
    TodoService,
    asked_system,
    todo_status,
)
from core.services.todo_dependency import is_blocked
from core.utils.todo_message import asks_gm_role, can_reply, sanction_url, task_button
from qm.api.auth import api_admin_required, not_while_viewing_as
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.people import person_json
from qm.api.query_args import search_arg, text_arg
from qm.api.schemas import (
    load_json_body,
    todo_comment_schema,
    todo_finish_schema,
    todo_reply_setting_schema,
    todo_schema,
    todo_step_schema,
    todo_step_update_schema,
    todo_system_schema,
    todo_take_schema,
    todo_update_schema,
)

todos_bp = Blueprint("api_todos", __name__)

todo_service = TodoService()
gm_role_service = GmRoleService()


def _log_json(entry: TodoLog) -> dict:
    return {
        "id": entry.id,
        "user": person_json(entry.user),
        "action": entry.action,
        "detail": entry.detail,
        "created_at": entry.created_at.isoformat(),
    }


def todo_json(todo: Todo) -> dict:
    """Serialize a task (the ``Todo`` schema).

    Args:
        todo: The task.

    Returns:
        What it is, its people, dates, what of its project it waits on, subtasks and log (the
        oldest entry first).
    """
    return {
        "id": todo.id,
        "title": todo.title,
        "body": todo.body,
        "source": todo.source,
        "links": todo.links,
        "origin_author": todo.origin_author,
        "button": task_button(todo),
        "asked_system": asked_system(todo),
        "can_reply": can_reply(todo),
        "asks_gm_role": asks_gm_role(todo),
        "sanction_url": sanction_url(todo),
        "infractions": [
            {"id": infraction.id, "severity": infraction.severity}
            for infraction in todo.infractions
        ],
        "status": todo_status(todo),
        "due_on": todo.due_on.isoformat() if todo.due_on else None,
        "in_channel": todo.in_channel,
        "project_id": todo.project_id,
        "after": [
            {"id": blocker.id, "title": blocker.title, "done": blocker.done_at is not None}
            for blocker in todo.blockers
        ],
        "blocked": is_blocked(todo),
        "created_at": todo.created_at.isoformat(),
        "created_by": person_json(todo.created_by),
        "changed_at": todo.changed_at.isoformat(),
        "assignee": person_json(todo.assignee),
        "done_at": todo.done_at.isoformat() if todo.done_at else None,
        "done_by": person_json(todo.done_by),
        "steps": [{"id": step.id, "label": step.label, "done": step.done} for step in todo.steps],
        "log": [_log_json(entry) for entry in todo.logs],
    }


def _known_arg(name: str, allowed: tuple[str, ...]) -> str | None:
    """A query parameter whose value must be known, or None when absent."""
    value = text_arg(name)
    if value is not None and value not in allowed:
        raise ValidationError(f"Unknown {name}.", field=name)
    return value


@todos_bp.route("/todos/", methods=["GET"])
@api_admin_required
def list_todos():
    """List the tasks of a view.

    Query parameters: ``view`` (``open`` by default, ``unassigned``, ``mine``, ``done``),
    ``source``, ``done_by`` (who finished them), ``search``, ``page``, ``per_page``.

    Returns:
        JSON pagination envelope of tasks.

    Raises:
        ValidationError: An unknown view or source.
    """
    page, per_page = parse_pagination_args()
    filters = TodoFilters(
        view=_known_arg("view", TODO_VIEWS) or TODO_VIEW_OPEN,
        user_id=g.api_user.id,
        source=_known_arg("source", TODO_SOURCES),
        done_by_id=text_arg("done_by"),
        search=search_arg(),
    )
    result = todo_service.list_paginated(filters, page, per_page)
    return paginated_response(
        [todo_json(todo) for todo in result.items], result.total, page, per_page
    )


@todos_bp.route("/todos/counts/", methods=["GET"])
@api_admin_required
def count_todos():
    """Count the tasks of each view, and those each admin finished.

    Returns:
        JSON ``open``, ``unassigned``, ``mine``, ``reports``, ``done`` and ``finishers``.
    """
    counts = todo_service.counts(g.api_user.id)
    counts["finishers"] = [
        {"user": user.to_public_dict(), "count": count} for user, count in counts["finishers"]
    ]
    return jsonify(counts)


@todos_bp.route("/todos/reply/", methods=["GET"])
@api_admin_required
def get_todo_reply():
    """Get what the caller usually answers once a member's request is done.

    Returns:
        JSON ``text``, ``gif_url`` and ``gif`` (the one sent: the club's when both are empty).
    """
    return jsonify(asdict(todo_service.proposed_reply(g.api_user.id)))


@todos_bp.route("/todos/reply/", methods=["PUT"])
@api_admin_required
@not_while_viewing_as
def save_todo_reply():
    """Set what the caller usually answers.

    Returns:
        The same as the ``GET``.
    """
    data = load_json_body(todo_reply_setting_schema)
    return jsonify(asdict(todo_service.save_reply(g.api_user.id, data["text"], data["gif_url"])))


@todos_bp.route("/todos/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def create_todo():
    """Create a task.

    Returns:
        The task, 201.
    """
    data = load_json_body(todo_schema)
    draft = TodoDraft(**{**data, "steps": tuple(data["steps"]), "after": tuple(data["after"])})
    return jsonify(todo_json(todo_service.create(draft, g.api_user.id))), 201


@todos_bp.route("/todos/<int:todo_id>/", methods=["GET"])
@api_admin_required
def get_todo(todo_id):
    """Get a task, open or finished.

    Args:
        todo_id: The task.

    Returns:
        The task.
    """
    return jsonify(todo_json(todo_service.get(todo_id)))


@todos_bp.route("/todos/<int:todo_id>/", methods=["PATCH"])
@api_admin_required
@not_while_viewing_as
def update_todo(todo_id):
    """Change an open task's title or deadline, or a project's: whether it is in the channel,
    what it waits on.

    Args:
        todo_id: The task.

    Returns:
        The task.
    """
    changes = load_json_body(todo_update_schema, partial=True)
    return jsonify(todo_json(todo_service.update(todo_id, g.api_user.id, changes)))


@todos_bp.route("/todos/<int:todo_id>/take/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def take_todo(todo_id):
    """Take a task, from another admin only with ``take_over``.

    Args:
        todo_id: The task.

    Returns:
        The task.
    """
    data = load_json_body(todo_take_schema, optional=True)
    todo = todo_service.take(todo_id, g.api_user.id, take_over=data["take_over"])
    return jsonify(todo_json(todo))


@todos_bp.route("/todos/<int:todo_id>/release/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def release_todo(todo_id):
    """Give back a task one took.

    Args:
        todo_id: The task.

    Returns:
        The task.
    """
    return jsonify(todo_json(todo_service.release(todo_id, g.api_user.id)))


@todos_bp.route("/todos/<int:todo_id>/finish/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def finish_todo(todo_id):
    """Finish a task, with subtasks left or still waiting only with ``force``; may answer its
    message.

    Args:
        todo_id: The task.

    Returns:
        The task.
    """
    data = load_json_body(todo_finish_schema, optional=True)
    reply = TodoReply(**data["reply"]) if data["reply"] else None
    ending = TodoEnding(force=data["force"], reply=reply)
    todo = todo_service.finish(todo_id, g.api_user.id, ending)
    return jsonify(todo_json(todo))


@todos_bp.route("/todos/<int:todo_id>/reopen/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def reopen_todo(todo_id):
    """Reopen a finished task, taken by the caller.

    Args:
        todo_id: The task.

    Returns:
        The task.
    """
    return jsonify(todo_json(todo_service.reopen(todo_id, g.api_user.id)))


@todos_bp.route("/todos/<int:todo_id>/comments/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def comment_todo(todo_id):
    """Comment a task.

    Args:
        todo_id: The task.

    Returns:
        The task, the comment in its log, 201.
    """
    message = load_json_body(todo_comment_schema)["message"]
    return jsonify(todo_json(todo_service.comment(todo_id, g.api_user.id, message))), 201


@todos_bp.route("/todos/<int:todo_id>/system/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def set_todo_system(todo_id):
    """Tell a task that the game system it asks for was created.

    Args:
        todo_id: The task.

    Returns:
        The task.
    """
    system_id = load_json_body(todo_system_schema)["system_id"]
    return jsonify(todo_json(todo_service.system_created(todo_id, g.api_user.id, system_id)))


@todos_bp.route("/todos/<int:todo_id>/gm-role/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def give_gm_role(todo_id):
    """Give the GM role a task asks for, and finish the task.

    Args:
        todo_id: The task.

    Returns:
        The task.
    """
    return jsonify(todo_json(gm_role_service.accept(todo_id, g.api_user.id)))


@todos_bp.route("/todos/<int:todo_id>/pictures/", methods=["GET"])
@api_admin_required
def list_todo_pictures(todo_id):
    """List the pictures of the message a system request was made from.

    Args:
        todo_id: The task.

    Returns:
        JSON list: ``id``, ``name`` and ``preview``, a small copy as a ``data:`` address.
    """
    return jsonify(
        [
            {
                "id": picture.id,
                "name": picture.name,
                "preview": f"data:image/webp;base64,{b64encode(picture.preview).decode()}",
            }
            for picture in todo_service.pictures(todo_id)
        ]
    )


@todos_bp.route("/todos/<int:todo_id>/pictures/<int:picture_id>/media/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def keep_todo_picture(todo_id, picture_id):
    """Add a picture of a task's message to the media library.

    Args:
        todo_id: The task.
        picture_id: The picture.

    Returns:
        JSON ``media_id``, 201.
    """
    media = todo_service.keep_picture(todo_id, picture_id, g.api_user.id)
    return jsonify({"media_id": media.id}), 201


@todos_bp.route("/todos/<int:todo_id>/steps/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def add_todo_step(todo_id):
    """Add a subtask.

    Args:
        todo_id: The task.

    Returns:
        The task, 201.
    """
    label = load_json_body(todo_step_schema)["label"]
    return jsonify(todo_json(todo_service.add_step(todo_id, g.api_user.id, label))), 201


@todos_bp.route("/todos/<int:todo_id>/steps/<int:step_id>/", methods=["PATCH", "DELETE"])
@api_admin_required
@not_while_viewing_as
def change_todo_step(todo_id, step_id):
    """Tick, untick or reword (``PATCH``), or remove (``DELETE``) a subtask.

    Args:
        todo_id: The task.
        step_id: The subtask.

    Returns:
        The task.
    """
    actor_id = g.api_user.id
    if request.method == "DELETE":
        return jsonify(todo_json(todo_service.remove_step(todo_id, step_id, actor_id)))
    data = load_json_body(todo_step_update_schema)
    if "label" in data:
        return jsonify(
            todo_json(todo_service.rename_step(todo_id, step_id, actor_id, data["label"]))
        )
    return jsonify(todo_json(todo_service.set_step(todo_id, step_id, actor_id, data["done"])))
