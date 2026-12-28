"""The admins' projects and their types (admins only: no permission grants them).

Each write answers with the project as it now is. Its post in the projects' forum follows
through the outbox.
"""

from flask import Blueprint, g, jsonify, request

from config.constants import PROJECT_VIEW_OPEN, PROJECT_VIEWS
from core.exceptions import NotFoundError, ValidationError
from core.models import (
    Project,
    ProjectKind,
    ProjectLog,
    ProjectMilestone,
    ProjectValidation,
    Todo,
)
from core.repositories.project import ProjectFilters
from core.services.project import ProjectDraft, ProjectService, deadline, post_url
from core.services.project_milestone import MilestoneDraft, ProjectMilestoneService
from core.services.project_progress import ProjectProgressService
from core.services.project_stats import ProjectStatsService
from core.services.project_validation import (
    ProjectValidationService,
    RequestDraft,
    ValidationAnswer,
    validated_frame,
)
from core.services.todo import todo_status
from qm.api.auth import api_admin_required, not_while_viewing_as
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.people import person_json
from qm.api.query_args import search_arg, text_arg
from qm.api.schemas import (
    load_json_body,
    project_answer_schema,
    project_conclusion_schema,
    project_end_schema,
    project_interest_schema,
    project_kind_schema,
    project_milestone_schema,
    project_schema,
    project_update_schema,
    project_validation_schema,
)

projects_bp = Blueprint("api_projects", __name__)

project_service = ProjectService()
milestone_service = ProjectMilestoneService()
progress_service = ProjectProgressService()
validation_service = ProjectValidationService()
stats_service = ProjectStatsService()


def _kind_json(kind: ProjectKind) -> dict:
    return {"id": kind.id, "name": kind.name}


def _milestone_json(milestone: ProjectMilestone) -> dict:
    return {
        "id": milestone.id,
        "title": milestone.title,
        "due_on": milestone.due_on.isoformat(),
        "lead": person_json(milestone.lead),
        "done_at": milestone.done_at.isoformat() if milestone.done_at else None,
    }


def _validation_json(validation: ProjectValidation) -> dict:
    return {
        "id": validation.id,
        "kind": validation.kind,
        "recap": validation.recap,
        "due_on": validation.due_on.isoformat() if validation.due_on else None,
        "asked_by": person_json(validation.asked_by),
        "created_at": validation.created_at.isoformat(),
        "closed_at": validation.closed_at.isoformat() if validation.closed_at else None,
        "closed_by": person_json(validation.closed_by),
        "conclusion": validation.conclusion,
        "majority": validation.majority,
        "min_votes": validation.min_votes,
        "closes_early": validation.closes_early,
        "outcome": validation.outcome,
        "answers": [
            {
                "user": person_json(answer.user),
                "choice": answer.choice,
                "comment": answer.comment,
                "answered_at": answer.answered_at.isoformat(),
            }
            for answer in validation.answers
        ],
    }


def _log_json(entry: ProjectLog) -> dict:
    return {
        "id": entry.id,
        "user": person_json(entry.user),
        "action": entry.action,
        "detail": entry.detail,
        "created_at": entry.created_at.isoformat(),
    }


def _task_json(todo: Todo) -> dict:
    """A task of the todo made for a project: what, where it stands, who has or did it."""
    return {
        "id": todo.id,
        "title": todo.title,
        "status": todo_status(todo),
        "assignee": person_json(todo.assignee),
        "done_by": person_json(todo.done_by),
    }


def project_json(project: Project) -> dict:
    """Serialize a project (the ``Project`` schema).

    Args:
        project: The project.

    Returns:
        What it is, its people, dates (its deadline: its last milestone's day), what it waits
        for while on hold, its milestones (by day), requests and tasks (the oldest first), its
        « Cadre validé » (the latest validation adopted), its post's link and when someone last
        wrote there, and its log (the oldest first).
    """
    frame, due_on = validated_frame(project), deadline(project)
    return {
        "id": project.id,
        "title": project.title,
        "kind": _kind_json(project.kind),
        "status": project.status,
        "lead": person_json(project.lead),
        "interested": [person_json(each.user) for each in project.interests],
        "due_on": due_on.isoformat() if due_on else None,
        "idle_days": project.idle_days,
        "opening": project.opening,
        "end_note": project.end_note,
        "created_by": person_json(project.created_by),
        "created_at": project.created_at.isoformat(),
        "ended_at": project.ended_at.isoformat() if project.ended_at else None,
        "post_url": post_url(project),
        "last_message_at": project.last_message_at.isoformat()
        if project.last_message_at
        else None,
        "waiting_for": project.waiting_for,
        "milestones": [_milestone_json(milestone) for milestone in project.milestones],
        "validations": [_validation_json(validation) for validation in project.validations],
        "frame_id": frame.id if frame else None,
        "tasks": [_task_json(todo) for todo in project.tasks],
        "log": [_log_json(entry) for entry in project.logs],
    }


def _note() -> str | None:
    """The ``note`` of a body that may be missing."""
    return load_json_body(project_end_schema, optional=True)["note"]


@projects_bp.route("/projects/", methods=["GET"])
@api_admin_required
def list_projects():
    """List the projects of a view.

    Query parameters: ``view`` (``open`` by default, ``mine``, ``to_answer``, ``waiting``,
    ``closed``), ``kind`` (a type's id), ``search``, ``page``, ``per_page``.

    Returns:
        JSON pagination envelope of projects.

    Raises:
        ValidationError: An unknown view.
    """
    page, per_page = parse_pagination_args()
    view = text_arg("view") or PROJECT_VIEW_OPEN
    if view not in PROJECT_VIEWS:
        raise ValidationError("Unknown view.", field="view")
    filters = ProjectFilters(
        view=view,
        user_id=g.api_user.id,
        kind_id=request.args.get("kind", type=int),
        search=search_arg(),
    )
    result = project_service.list_paginated(filters, page, per_page)
    return paginated_response(
        [project_json(project) for project in result.items], result.total, page, per_page
    )


@projects_bp.route("/projects/counts/", methods=["GET"])
@api_admin_required
def count_projects():
    """Count the projects of each view, and say whether the forum is set.

    Returns:
        JSON ``open``, ``mine``, ``closed`` and ``forum_set``.
    """
    counts = project_service.counts(g.api_user.id)
    return jsonify({**counts, "forum_set": bool(project_service.forum_id())})


@projects_bp.route("/projects/stats/", methods=["GET"])
@api_admin_required
def project_statistics():
    """The projects' figures of a year, in all and by type.

    Query parameters: ``year`` (the current one by default).

    Returns:
        JSON ``year``, ``years``, ``total`` and ``kinds``.
    """
    year = request.args.get("year", type=int)
    return jsonify(stats_service.statistics(year))


@projects_bp.route("/projects/admins/", methods=["GET"])
@api_admin_required
def list_project_admins():
    """List who may be in charge of a project: the admins QuestMaster saw last.

    Returns:
        JSON list of people.
    """
    return jsonify([admin.to_public_dict() for admin in project_service.admins()])


@projects_bp.route("/projects/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def create_project():
    """Start a project; the bot opens its post, or takes the one given.

    Returns:
        The project, 201.
    """
    draft = ProjectDraft(**load_json_body(project_schema))
    return jsonify(project_json(project_service.create(draft, g.api_user.id))), 201


@projects_bp.route("/projects/<int:project_id>/", methods=["GET"])
@api_admin_required
def get_project(project_id):
    """Get a project, open or ended.

    Args:
        project_id: The project.

    Returns:
        The project.
    """
    return jsonify(project_json(project_service.get(project_id)))


@projects_bp.route("/projects/<int:project_id>/", methods=["PATCH"])
@api_admin_required
@not_while_viewing_as
def update_project(project_id):
    """Change an open project: title, type, idle period, lead, idea or under way.

    Args:
        project_id: The project.

    Returns:
        The project.
    """
    changes = load_json_body(project_update_schema, partial=True)
    return jsonify(project_json(project_service.update(project_id, g.api_user.id, changes)))


@projects_bp.route("/projects/<int:project_id>/finish/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def finish_project(project_id):
    """Finish a project, with a summary if any.

    Args:
        project_id: The project.

    Returns:
        The project.
    """
    return jsonify(project_json(project_service.finish(project_id, g.api_user.id, _note())))


@projects_bp.route("/projects/<int:project_id>/drop/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def drop_project(project_id):
    """Abandon a project, saying why.

    Args:
        project_id: The project.

    Returns:
        The project.
    """
    return jsonify(project_json(project_service.drop(project_id, g.api_user.id, _note())))


@projects_bp.route("/projects/<int:project_id>/reopen/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def reopen_project(project_id):
    """Reopen an ended project.

    Args:
        project_id: The project.

    Returns:
        The project.
    """
    return jsonify(project_json(project_service.reopen(project_id, g.api_user.id)))


@projects_bp.route("/projects/<int:project_id>/interest/", methods=["PUT"])
@api_admin_required
@not_while_viewing_as
def set_project_interest(project_id):
    """Say the caller is interested in an open project, or no longer.

    Args:
        project_id: The project.

    Returns:
        The project.
    """
    interested = load_json_body(project_interest_schema)["interested"]
    project = project_service.set_interest(project_id, g.api_user.id, interested)
    return jsonify(project_json(project))


@projects_bp.route("/project-kinds/", methods=["GET"])
@api_admin_required
def list_project_kinds():
    """List the types of project.

    Returns:
        JSON list of types, by name.
    """
    return jsonify([_kind_json(kind) for kind in project_service.list_kinds()])


@projects_bp.route("/project-kinds/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def create_project_kind():
    """Add a type of project; its tag is made on the forum.

    Returns:
        The type, 201.
    """
    name = load_json_body(project_kind_schema)["name"]
    return jsonify(_kind_json(project_service.create_kind(name))), 201


@projects_bp.route("/project-kinds/<int:kind_id>/", methods=["PATCH"])
@api_admin_required
@not_while_viewing_as
def rename_project_kind(kind_id):
    """Rename a type; its tag follows.

    Args:
        kind_id: The type.

    Returns:
        The type.
    """
    name = load_json_body(project_kind_schema)["name"]
    return jsonify(_kind_json(project_service.rename_kind(kind_id, name)))


@projects_bp.route("/project-kinds/<int:kind_id>/", methods=["DELETE"])
@api_admin_required
@not_while_viewing_as
def delete_project_kind(kind_id):
    """Delete a type no project has.

    Args:
        kind_id: The type.

    Returns:
        Empty, 204.
    """
    project_service.delete_kind(kind_id)
    return "", 204


@projects_bp.route("/projects/<int:project_id>/milestones/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def add_project_milestone(project_id):
    """Add a milestone to an open project.

    Args:
        project_id: The project.

    Returns:
        The project, 201.
    """
    body = load_json_body(project_milestone_schema)
    draft = MilestoneDraft(body.get("title"), body.get("due_on"), body.get("lead_id"))
    project = milestone_service.add_milestone(project_id, g.api_user.id, draft)
    return jsonify(project_json(project)), 201


@projects_bp.route("/projects/<int:project_id>/milestones/<int:milestone_id>/", methods=["PATCH"])
@api_admin_required
@not_while_viewing_as
def update_project_milestone(project_id, milestone_id):
    """Change a milestone of an open project, or check it.

    Args:
        project_id: The project.
        milestone_id: The milestone.

    Returns:
        The project.
    """
    changes = load_json_body(project_milestone_schema, partial=True)
    project = milestone_service.update_milestone(project_id, milestone_id, g.api_user.id, changes)
    return jsonify(project_json(project))


@projects_bp.route("/projects/<int:project_id>/milestones/<int:milestone_id>/", methods=["DELETE"])
@api_admin_required
@not_while_viewing_as
def remove_project_milestone(project_id, milestone_id):
    """Remove a milestone of an open project.

    Args:
        project_id: The project.
        milestone_id: The milestone.

    Returns:
        The project.
    """
    project = milestone_service.remove_milestone(project_id, milestone_id, g.api_user.id)
    return jsonify(project_json(project))


@projects_bp.route("/projects/<int:project_id>/validations/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def ask_project_validation(project_id):
    """Ask the admins' opinion on an open project, or share a piece of news; the bot posts it.

    Args:
        project_id: The project.

    Returns:
        The project, 201.
    """
    body = load_json_body(project_validation_schema)
    draft = RequestDraft(kind=body["kind"], recap=body["recap"], due_on=body["due_on"])
    project = validation_service.ask(project_id, g.api_user.id, draft)
    return jsonify(project_json(project)), 201


def _validation_of(project_id: int, validation_id: int) -> None:
    """Refuse a validation of another project than the address's."""
    project = project_service.get(project_id)
    if not any(validation.id == validation_id for validation in project.validations):
        raise NotFoundError(
            "Validation not found", resource_type="ProjectValidation", resource_id=validation_id
        )


@projects_bp.route(
    "/projects/<int:project_id>/validations/<int:validation_id>/answer/", methods=["PUT"]
)
@api_admin_required
@not_while_viewing_as
def answer_project_validation(project_id, validation_id):
    """Answer an open validation, with a comment if any, or change one's answer.

    Args:
        project_id: The project.
        validation_id: The validation.

    Returns:
        The project.
    """
    _validation_of(project_id, validation_id)
    body = load_json_body(project_answer_schema)
    given = ValidationAnswer(choice=body["choice"], comment=body["comment"])
    validation_service.answer(validation_id, g.api_user.id, given)
    return jsonify(project_json(project_service.get(project_id)))


@projects_bp.route(
    "/projects/<int:project_id>/validations/<int:validation_id>/close/", methods=["POST"]
)
@api_admin_required
@not_while_viewing_as
def close_project_validation(project_id, validation_id):
    """Close a request (the project's lead, or any admin without one): a consultation with its
    conclusion, a validation counted now, its conclusion optional.

    Args:
        project_id: The project.
        validation_id: The validation.

    Returns:
        The project.
    """
    _validation_of(project_id, validation_id)
    conclusion = load_json_body(project_conclusion_schema)["conclusion"]
    project = validation_service.close(validation_id, g.api_user.id, conclusion)
    return jsonify(project_json(project))


@projects_bp.route(
    "/projects/<int:project_id>/validations/<int:validation_id>/conclusion/", methods=["PUT"]
)
@api_admin_required
@not_while_viewing_as
def conclude_project_validation(project_id, validation_id):
    """Write the conclusion of a validation closed without one; the bot posts it.

    Args:
        project_id: The project.
        validation_id: The validation.

    Returns:
        The project.
    """
    _validation_of(project_id, validation_id)
    conclusion = load_json_body(project_conclusion_schema)["conclusion"]
    project = validation_service.conclude(validation_id, g.api_user.id, conclusion)
    return jsonify(project_json(project))


@projects_bp.route("/projects/<int:project_id>/hold/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def put_project_on_hold(project_id):
    """Put an open project « En attente », saying what it waits for; the bot posts it.

    Args:
        project_id: The project.

    Returns:
        The project.
    """
    project = progress_service.put_on_hold(project_id, g.api_user.id, _note())
    return jsonify(project_json(project))


@projects_bp.route("/projects/<int:project_id>/resume/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def resume_project(project_id):
    """Put a project on hold back under way, with a message if any; the bot posts it.

    Args:
        project_id: The project.

    Returns:
        The project.
    """
    return jsonify(project_json(progress_service.resume(project_id, g.api_user.id, _note())))


@projects_bp.route("/projects/<int:project_id>/inform/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def inform_project(project_id):
    """Share a piece of news of an open project: the bot posts it, its log keeps it.

    Args:
        project_id: The project.

    Returns:
        The project.
    """
    return jsonify(project_json(progress_service.inform(project_id, g.api_user.id, _note())))
