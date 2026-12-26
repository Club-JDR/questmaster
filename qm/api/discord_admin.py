"""Discord infrastructure administration: game categories and the outbox queue.

* Categories (``channel.manage``): the Discord categories game channels are
  filed under, their fill level, and the auto-provisioning settings
  (``ChannelService``, ``SettingsService``).
* Outbox tasks (``discord_task.manage``): watch the Discord outbox, retry or
  give up on a task (``DiscordOutboxService``).
* The server's channels and roles by name (``discord.send``, so every admin): the
  scheduler's copy the pickers read, and asking it to read the server again
  (``DiscordDirectoryService``).
"""

from flask import Blueprint, g, jsonify, request

from config.constants import DISCORD_CATEGORY_CHANNEL_LIMIT
from core.models.discord_task import DISCORD_TASK_STATUSES, DiscordTask
from core.permissions import CHANNEL_MANAGE, DISCORD_SEND, DISCORD_TASK_MANAGE
from core.repositories.list_filters import DiscordTaskFilters
from core.services.channel import ChannelService
from core.services.discord import DiscordService
from core.services.discord_directory import DiscordDirectoryService
from core.services.discord_outbox import DiscordOutboxService
from core.services.setting import SettingsService
from qm.api.auth import api_permission_required
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.query_args import bounds_arg, utc_arg
from qm.api.schemas import (
    category_create_schema,
    category_settings_schema,
    category_update_schema,
    load_json_body,
)

discord_admin_bp = Blueprint("api_discord_admin", __name__, url_prefix="/discord")

channel_service = ChannelService()
discord_service = DiscordService()
settings_service = SettingsService()
outbox_service = DiscordOutboxService()
directory_service = DiscordDirectoryService(discord_service)


# ---------------------------------------------------------------------------
# The server's channels and roles
# ---------------------------------------------------------------------------


@discord_admin_bp.route("/directory/", methods=["GET"])
@api_permission_required(DISCORD_SEND)
def get_directory():
    """The server's channels and roles by name, as the scheduler last read them (never Discord).

    Returns:
        JSON ``{"channels": [{"id", "name", "kind", "category"}], "roles": [{"id", "name"}],
        "read_at", "refreshing"}``.
    """
    return jsonify(directory_service.get())


@discord_admin_bp.route("/directory/refresh/", methods=["POST"])
@api_permission_required(DISCORD_SEND)
def refresh_directory():
    """Ask the scheduler to read the server's channels and roles again, within a minute.

    Returns:
        Tuple of (JSON directory, now ``refreshing``, 202).
    """
    directory_service.ask_refresh()
    return jsonify(directory_service.get()), 202


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------


def _category_settings() -> dict:
    return {
        "auto_threshold": settings_service.get_category_auto_threshold(),
        "channel_limit": DISCORD_CATEGORY_CHANNEL_LIMIT,
        "name_templates": settings_service.get_category_name_templates(),
    }


@discord_admin_bp.route("/categories/", methods=["GET"])
@api_permission_required(CHANNEL_MANAGE)
def list_categories():
    """List the game categories with their fill level.

    Returns:
        JSON array of ``{"id", "type", "size"}``.
    """
    return jsonify([channel.to_dict() for channel in channel_service.get_all()])


@discord_admin_bp.route("/categories/", methods=["POST"])
@api_permission_required(CHANNEL_MANAGE)
def create_category():
    """Create a Discord category for a game type (named from its template) and track it.

    Returns:
        Tuple of (JSON category, 201).

    Raises:
        ValidationError: If the game type is unknown.
        DiscordAPIError: If Discord refuses the category (502, nothing tracked).
    """
    body = load_json_body(category_create_schema)
    channel = channel_service.create_category(discord_service, type=body["type"])
    return jsonify(channel.to_dict()), 201


@discord_admin_bp.route("/categories/reconcile/", methods=["POST"])
@api_permission_required(CHANNEL_MANAGE)
def reconcile_categories():
    """Re-count every category's channels on Discord and correct the stored sizes.

    Returns:
        JSON ``{"corrections": [{"id", "old", "new"}]}`` (empty when all matched).

    Raises:
        DiscordAPIError: If Discord cannot list the channels (502).
    """
    return jsonify({"corrections": channel_service.reconcile_sizes(discord_service)})


@discord_admin_bp.route("/categories/<channel_id>/", methods=["GET"])
@api_permission_required(CHANNEL_MANAGE)
def get_category(channel_id):
    """Get a category (the admin edit form's starting values).

    Args:
        channel_id: Discord category ID.

    Returns:
        JSON category.

    Raises:
        NotFoundError: If the category is not tracked.
    """
    return jsonify(channel_service.get_by_id(channel_id).to_dict())


@discord_admin_bp.route("/categories/<channel_id>/", methods=["PATCH"])
@api_permission_required(CHANNEL_MANAGE)
def update_category(channel_id):
    """Correct a category's game type or fill level.

    Args:
        channel_id: Discord category ID.

    Returns:
        JSON updated category.

    Raises:
        ValidationError: If the body is invalid.
    """
    data = load_json_body(category_update_schema, partial=True)
    return jsonify(channel_service.update(channel_id, data).to_dict())


@discord_admin_bp.route("/categories/<channel_id>/", methods=["DELETE"])
@api_permission_required(CHANNEL_MANAGE)
def delete_category(channel_id):
    """Stop tracking a category (the Discord category itself is left alone).

    Args:
        channel_id: Discord category ID.

    Returns:
        Empty 204 response.
    """
    channel_service.delete(channel_id)
    return "", 204


@discord_admin_bp.route("/category-settings/", methods=["GET"])
@api_permission_required(CHANNEL_MANAGE)
def get_category_settings():
    """Get the auto-provisioning threshold and the category name templates.

    Returns:
        JSON ``{"auto_threshold", "channel_limit", "name_templates"}``.
    """
    return jsonify(_category_settings())


@discord_admin_bp.route("/category-settings/", methods=["PATCH"])
@api_permission_required(CHANNEL_MANAGE)
def update_category_settings():
    """Update the auto-provisioning threshold and/or name templates (``{n}`` required).

    Returns:
        JSON settings after the change.

    Raises:
        ValidationError: If the threshold is out of bounds or a template is
            empty, lacks ``{n}`` or names an unknown game type (nothing is then changed).
    """
    body = load_json_body(category_settings_schema)
    settings_service.update_category_settings(
        body.get("auto_threshold"), body.get("name_templates"), updated_by_id=g.api_user.id
    )
    return jsonify(_category_settings())


# ---------------------------------------------------------------------------
# Outbox tasks
# ---------------------------------------------------------------------------


def _task_dict(task: DiscordTask) -> dict:
    """Serialise an outbox task (the ``DiscordTask`` schema).

    Args:
        task: DiscordTask instance.

    Returns:
        The task, with a short summary of its game.
    """
    game = task.game
    return {
        **task.to_dict(),
        "game": {"id": game.id, "slug": game.slug, "name": game.name} if game else None,
    }


@discord_admin_bp.route("/tasks/", methods=["GET"])
@api_permission_required(DISCORD_TASK_MANAGE)
def list_tasks():
    """List the outbox tasks, newest first, paginated.

    Query parameters:
        page, per_page: Pagination.
        status: Keep one status (``pending``, ``done``, ``failed``, ``cancelled``).
        start, end: Created from / until these ISO 8601 instants (no offset = UTC).
        min_attempts, max_attempts: Attempt count bounds (included).

    Returns:
        Paginated JSON envelope of tasks.

    Raises:
        ValidationError: If a date or an attempt bound is invalid.
    """
    page, per_page = parse_pagination_args()
    status = request.args.get("status") or None
    if status not in DISCORD_TASK_STATUSES:
        status = None
    filters = DiscordTaskFilters(
        status=status,
        start=utc_arg("start"),
        end=utc_arg("end"),
        attempts=bounds_arg("min_attempts", "max_attempts"),
    )
    pagination = outbox_service.list_paginated(page=page, per_page=per_page, filters=filters)
    return paginated_response(
        [_task_dict(t) for t in pagination.items], pagination.total, page, per_page
    )


@discord_admin_bp.route("/tasks/counts/", methods=["GET"])
@api_permission_required(DISCORD_TASK_MANAGE)
def count_tasks():
    """Count the outbox tasks per status.

    Returns:
        JSON mapping of every status to its count.
    """
    counts = outbox_service.count_by_status()
    return jsonify({status: counts.get(status, 0) for status in DISCORD_TASK_STATUSES})


@discord_admin_bp.route("/tasks/<int:task_id>/retry/", methods=["POST"])
@api_permission_required(DISCORD_TASK_MANAGE)
def retry_task(task_id):
    """Requeue a task to run within seconds, attempts reset.

    Args:
        task_id: DiscordTask ID.

    Returns:
        JSON pending task.

    Raises:
        NotFoundError: If the task does not exist.
        ValidationError: If the task already succeeded.
    """
    return jsonify(_task_dict(outbox_service.retry(task_id)))


@discord_admin_bp.route("/tasks/<int:task_id>/cancel/", methods=["POST"])
@api_permission_required(DISCORD_TASK_MANAGE)
def cancel_task(task_id):
    """Give up on a pending or failed task.

    Args:
        task_id: DiscordTask ID.

    Returns:
        JSON cancelled task.

    Raises:
        NotFoundError: If the task does not exist.
        ValidationError: If the task is done or already cancelled.
    """
    return jsonify(_task_dict(outbox_service.cancel(task_id)))
