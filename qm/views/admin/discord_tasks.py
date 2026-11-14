"""Admin routes for the Discord outbox: watch the queue, retry or drop a task."""

# Third-party imports
from flask import flash, redirect, render_template, request, url_for

# Local imports
from config.constants import ADMIN_PAGE_SIZE
from core.exceptions import NotFoundError, ValidationError
from core.models.discord_task import DISCORD_TASK_STATUSES
from core.services.discord_outbox import DiscordOutboxService
from qm.views.admin import admin_bp, get_list_params
from qm.views.auth import require_permission

outbox_service = DiscordOutboxService()

STATUS_LABELS = {
    "pending": "En attente",
    "failed": "Échec",
    "done": "Terminée",
    "cancelled": "Abandonnée",
}

TASK_TYPE_LABELS = {
    "grant_game_access": "Accès au salon",
    "revoke_game_access": "Retrait de l'accès au salon",
    "game_embed": "Message",
    "sync_game_type": "Changement de type",
    "delete_game_channel": "Suppression du salon",
    "delete_role": "Suppression du rôle",
    "delete_message": "Suppression de l'annonce",
    "setup_game_resources": "Publication (rôle, salon, annonce)",
}

EMBED_TYPE_LABELS = {
    "annonce": "mise à jour de l'annonce",
    "register": "inscription",
    "add-session": "nouvelle session",
    "edit-session": "session modifiée",
    "del-session": "session supprimée",
    "session-reminder": "rappel de session",
}


def _back_to_list():
    """Redirect to the list, keeping the status filter and page the action came from."""
    return redirect(
        url_for(
            "admin.list_discord_tasks",
            status=request.form.get("status") or None,
            page=request.form.get("page") or None,
        )
    )


@admin_bp.route("/discord/tasks/", methods=["GET"])
@require_permission("discord_task.manage")
def list_discord_tasks():
    """List the Discord outbox tasks, newest first, filterable by status."""
    page, _ = get_list_params()
    status = request.args.get("status") or ""
    if status not in DISCORD_TASK_STATUSES:
        status = ""
    return render_template(
        "admin/discord/tasks.html",
        pagination=outbox_service.list_paginated(
            page=page, per_page=ADMIN_PAGE_SIZE, status=status or None
        ),
        counts=outbox_service.count_by_status(),
        status=status,
        status_labels=STATUS_LABELS,
        task_type_labels=TASK_TYPE_LABELS,
        embed_type_labels=EMBED_TYPE_LABELS,
    )


@admin_bp.route("/discord/tasks/<int:task_id>/retry", methods=["POST"])
@require_permission("discord_task.manage")
def retry_discord_task(task_id):
    """Requeue a task to run as soon as possible."""
    try:
        outbox_service.retry(task_id)
        flash("Tâche remise en file : elle sera exécutée dans quelques secondes.", "success")
    except NotFoundError:
        flash("Tâche introuvable.", "danger")
    except ValidationError:
        flash("Cette tâche est déjà terminée.", "warning")
    return _back_to_list()


@admin_bp.route("/discord/tasks/<int:task_id>/cancel", methods=["POST"])
@require_permission("discord_task.manage")
def cancel_discord_task(task_id):
    """Give up on a pending or failed task."""
    try:
        outbox_service.cancel(task_id)
        flash("Tâche abandonnée.", "success")
    except NotFoundError:
        flash("Tâche introuvable.", "danger")
    except ValidationError:
        flash("Seule une tâche en attente ou en échec peut être abandonnée.", "warning")
    return _back_to_list()
