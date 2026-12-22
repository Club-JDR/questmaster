"""Flask CLI commands: Discord slash commands and outbox, cache maintenance."""

from collections.abc import Callable
from pathlib import Path

import click
from flask import current_app
from flask.cli import with_appcontext

from config.constants import (
    AGE_BRACKET_LABELS,
    AGE_BRACKETS_WELCOME,
    ALERT_MESSAGE_MAX_LENGTH,
    ALERT_REASONS,
    HELP_SEARCH_MAX_LENGTH,
    INFRACTION_SEVERITY_LABELS,
    TODO_TITLE_MAX_LENGTH,
)
from core.exceptions import NotFoundError, ValidationError
from core.extensions import cache
from core.services.decision_interaction import DECISION_COMMAND
from core.services.help_interaction import HELP_COMMAND, HELP_QUESTION_OPTION
from core.services.project_interaction import PROJECT_COMMAND
from core.services.todo_interaction import ADD_COMMAND
from core.utils.welcome_modal import WELCOME_COMMAND

# Discord application-command definitions (type 1 = CHAT_INPUT, type 3 = MESSAGE, in the
# Apps menu of a message; option type 3 = STRING, type 4 = INTEGER, type 6 = USER).
# Guild-scoped registration is deliberate: it propagates instantly and
# QuestMaster serves a single guild.
SLASH_COMMANDS = [
    {
        "name": "info",
        "description": "Affiche les infos de la partie de ce salon",
        "type": 1,
    },
    {
        "name": "signaler",
        "description": "Signaler un problème aux MJ/admins",
        "type": 1,
        "options": [
            {
                "name": "message",
                "description": "Votre message",
                "type": 3,
                "required": True,
                "max_length": ALERT_MESSAGE_MAX_LENGTH,
            },
            {
                "name": "motif",
                "description": "De quoi s'agit-il ?",
                "type": 3,
                "required": False,
                "choices": [{"name": label, "value": key} for key, label in ALERT_REASONS.items()],
            },
            {
                "name": "personne",
                "description": "La personne concernée (MJ ou joueur·euse de la partie)",
                "type": 6,
                "required": False,
            },
            {
                "name": "session",
                "description": "Début de la session concernée (JJ/MM/AAAA HH:MM)",
                "type": 3,
                "required": False,
            },
        ],
    },
    {
        "name": "notifier",
        "description": "Notifier les joueur·euses (MJ)",
        "type": 1,
        "options": [
            {"name": "message", "description": "Message à envoyer", "type": 3, "required": True}
        ],
    },
    {
        "name": "ajouter-session",
        "description": "Ajouter une session (MJ)",
        "type": 1,
        "options": [
            {
                "name": "debut",
                "description": "Début (JJ/MM/AAAA HH:MM)",
                "type": 3,
                "required": True,
            },
            {
                "name": "duree",
                "description": "Durée (ex. 3h ou 2h30) — défaut : durée de session de la partie",
                "type": 3,
                "required": False,
            },
            {
                "name": "fin",
                "description": "Fin (JJ/MM/AAAA HH:MM) — prioritaire sur la durée",
                "type": 3,
                "required": False,
            },
        ],
    },
    {
        "name": "editer-session",
        "description": "Modifier une session existante (MJ)",
        "type": 1,
        "options": [
            {
                "name": "debut",
                "description": "Début actuel de la session (JJ/MM/AAAA HH:MM)",
                "type": 3,
                "required": True,
            },
            {
                "name": "nouveau_debut",
                "description": "Nouveau début (JJ/MM/AAAA HH:MM)",
                "type": 3,
                "required": True,
            },
            {
                "name": "duree",
                "description": "Durée (ex. 3h ou 2h30) — défaut : durée actuelle de la session",
                "type": 3,
                "required": False,
            },
            {
                "name": "nouvelle_fin",
                "description": "Nouvelle fin (JJ/MM/AAAA HH:MM) — prioritaire sur la durée",
                "type": 3,
                "required": False,
            },
        ],
    },
    {
        "name": "supprimer-session",
        "description": "Supprimer une session (MJ)",
        "type": 1,
        "options": [
            {
                "name": "debut",
                "description": "Début de la session à supprimer (JJ/MM/AAAA HH:MM)",
                "type": 3,
                "required": True,
            },
        ],
    },
    {
        "name": "inscrire",
        "description": "Inscrire un·e joueur·euse à la partie de ce salon (MJ)",
        "type": 1,
        "options": [
            {
                "name": "membre",
                "description": "Membre à inscrire",
                "type": 6,
                "required": True,
            },
        ],
    },
    {
        "name": "desinscrire",
        "description": "Désinscrire un·e joueur·euse de la partie de ce salon (MJ)",
        "type": 1,
        "options": [
            {
                "name": "membre",
                "description": "Membre à désinscrire",
                "type": 6,
                "required": True,
            },
        ],
    },
    {
        "name": "ouvrir",
        "description": "Ouvrir les inscriptions de la partie (MJ)",
        "type": 1,
    },
    {
        "name": "fermer",
        "description": "Fermer les inscriptions de la partie (MJ)",
        "type": 1,
    },
    {
        "name": "publier",
        "description": "Publier l'annonce de la partie de ce salon (MJ)",
        "type": 1,
    },
    {
        "name": "pause",
        "description": "Mettre la campagne en pause, sans rappels (MJ)",
        "type": 1,
        "options": [
            {
                "name": "jusquau",
                "description": "Date de reprise (JJ/MM/AAAA) — défaut : jusqu'à /reprendre",
                "type": 3,
                "required": False,
            },
        ],
    },
    {
        "name": "reprendre",
        "description": "Reprendre la campagne en pause (MJ)",
        "type": 1,
    },
    {
        "name": "badges",
        "description": "Afficher les badges d'un membre",
        "type": 1,
        "options": [
            {
                "name": "membre",
                "description": "Membre à consulter (vous par défaut)",
                "type": 6,
                "required": False,
            },
        ],
    },
    {
        "name": "mon-agenda",
        "description": "Affiche vos prochaines sessions (MJ, joueur·euse, spectateur·ice)",
        "type": 1,
    },
    {
        "name": "avertir",
        "description": "Enregistrer une infraction pour un membre (admin)",
        "type": 1,
        "default_member_permissions": "0",
        "options": [
            {
                "name": "membre",
                "description": "Membre concerné",
                "type": 6,
                "required": True,
            },
            {
                "name": "raison",
                "description": "Raison / détail de l'infraction",
                "type": 3,
                "required": True,
            },
            {
                "name": "gravite",
                "description": "Gravité — défaut : rappel à l'ordre",
                "type": 4,
                "required": False,
                "choices": [
                    {"name": label, "value": value}
                    for value, label in INFRACTION_SEVERITY_LABELS.items()
                ],
            },
            {
                "name": "article",
                "description": "Article non respecté, et comment (proposés pendant la frappe)",
                "type": 3,
                "required": False,
                "autocomplete": True,
            },
            {
                "name": "lien",
                "description": "Lien vers le post de modération",
                "type": 3,
                "required": False,
            },
        ],
    },
    {
        "name": "infractions",
        "description": "Lister les infractions d'un membre (admin)",
        "type": 1,
        "default_member_permissions": "0",
        "options": [
            {
                "name": "membre",
                "description": "Membre à consulter",
                "type": 6,
                "required": True,
            },
        ],
    },
    {
        "name": "todo",
        "description": "Ajouter une tâche à la todo des admins (admin)",
        "type": 1,
        "options": [
            {
                "name": "titre",
                "description": "Ce qu'il y a à faire",
                "type": 3,
                "required": True,
                "max_length": TODO_TITLE_MAX_LENGTH,
            },
            {
                "name": "date_limite",
                "description": "À faire avant le (JJ/MM/AAAA)",
                "type": 3,
                "required": False,
            },
        ],
    },
    {
        "name": "accueillir",
        "description": "Accueillir un membre : rôle joueur et tranche d'âge, sans rien poster",
        "type": 1,
        "options": [
            {
                "name": "membre",
                "description": "Son nom, ou son identifiant Discord",
                "type": 6,
                "required": True,
            },
            {
                "name": "tranche",
                "description": "D'après sa présentation (pas d'inscription avant 15 ans)",
                "type": 3,
                "required": True,
                "choices": [
                    {"name": AGE_BRACKET_LABELS[key], "value": key} for key in AGE_BRACKETS_WELCOME
                ],
            },
        ],
    },
    {
        "name": "role-mj",
        "description": "Demander le rôle MJ, ou le donner à un membre",
        "type": 1,
        "options": [
            {
                "name": "membre",
                "description": "À qui le donner (admins et accueil) ; vide : pour vous",
                "type": 6,
                "required": False,
            },
        ],
    },
    {
        "name": DECISION_COMMAND,
        "description": "Demander une décision aux admins : un formulaire, puis un vote (admin)",
        "type": 1,
    },
    {
        "name": PROJECT_COMMAND,
        "description": "Suivre un projet des admins : un nouveau, ou le post du forum où l'on est (admin)",
        "type": 1,
    },
    {
        "name": HELP_COMMAND,
        "description": "Chercher une réponse dans l'aide du Club (FAQ et guide de QuestMaster)",
        "type": 1,
        "options": [
            {
                "name": HELP_QUESTION_OPTION,
                "description": "Votre question, en quelques mots",
                "type": 3,
                "required": True,
                "max_length": HELP_SEARCH_MAX_LENGTH,
            },
        ],
    },
    {"name": ADD_COMMAND, "type": 3},
    {"name": WELCOME_COMMAND, "type": 3},
]

#: The user guide's files, copied to the help centre at each deploy.
HELP_GUIDE_DIR = Path(__file__).parent / "help"


@click.command("sync-discord-commands")
@with_appcontext
def sync_discord_commands():
    """Register/update the guild's slash commands with Discord."""
    from core.services import DiscordService

    DiscordService().register_guild_commands(current_app.config["DISCORD_APP_ID"], SLASH_COMMANDS)
    click.echo(f"Registered {len(SLASH_COMMANDS)} commands.")


@click.command("sync-help-guide")
@click.option("--check", is_flag=True, help="Only check the files; change nothing.")
@with_appcontext
def sync_help_guide(check: bool):
    """Copy the user guide's files to the help centre (run at each deploy).

    New files become articles, changed ones are updated, articles whose file is gone are
    removed. The admins' search settings on them are kept. Nothing changes if a file is wrong.
    """
    from core.services.help_guide import HelpGuideService, read_guide

    service = HelpGuideService()
    files = read_guide(HELP_GUIDE_DIR)
    if check:
        errors = service.check(files)
        for line in errors:
            click.echo(line, err=True)
        if errors:
            raise click.ClickException(f"{len(errors)} problems in the guide's files.")
        click.echo(f"{len(files)} guide files are right.")
        return
    try:
        result = service.sync(files)
    except ValidationError as exc:
        for line in exc.details.get("errors", []):
            click.echo(line, err=True)
        raise click.ClickException("The guide's files are wrong: nothing changed.") from exc
    click.echo(
        f"Help guide: {len(result.created)} new, {len(result.updated)} changed, "
        f"{len(result.removed)} removed."
    )


# Named cache targets, each backed by the owning service's own invalidation
# method (see each service's `clear_cache`/`invalidate_all`) — kept here as a
# single shared dispatch table so both `flask clear-cache` and the admin
# settings page's cache panel stay thin callers instead of duplicating it.
CACHE_TARGETS = ("systems", "vtts", "club-stats", "badges", "stats", "discord", "site")


def _cache_target_handlers() -> dict[str, Callable[[], None]]:
    """Build the TARGET -> invalidation-callable mapping.

    Deferred imports keep this out of the module's import-time footprint
    (mirrors ``sync_discord_commands`` above) and sidestep the circular
    import a top-level service import could create.

    Returns:
        Dict mapping each name in ``CACHE_TARGETS`` to a zero-argument
        callable that clears that surface.
    """
    from core.services.content import ContentService
    from core.services.discord import DiscordService
    from core.services.showcase import ShowcaseService
    from core.services.special_event import SpecialEventService
    from core.services.stats import StatsService
    from core.services.system import SystemService
    from core.services.trophy import TrophyService
    from core.services.vtt import VttService

    def clear_leaderboard_cache() -> None:
        TrophyService.clear_leaderboard_cache()
        SpecialEventService().clear_leaderboard_cache()

    def clear_site_cache() -> None:
        ContentService.clear_cache()
        ShowcaseService.clear_cache()

    return {
        "systems": SystemService.clear_cache,
        "vtts": VttService.clear_cache,
        "club-stats": StatsService.invalidate_club,
        "badges": clear_leaderboard_cache,
        "stats": StatsService.invalidate_all,
        "discord": DiscordService.clear_cache,
        "site": clear_site_cache,
    }


def clear_cache_target(target: str) -> None:
    """Clear one named cached surface, or the whole cache backend for ``"all"``.

    Shared by the ``clear-cache`` CLI command and the admin settings page's
    cache-maintenance panel.

    Args:
        target: ``"all"``, or one of ``CACHE_TARGETS``.

    Raises:
        ValidationError: If target is neither ``"all"`` nor a known target.
    """
    if target == "all":
        cache.clear()
        return
    handlers = _cache_target_handlers()
    if target not in handlers:
        raise ValidationError("Unknown cache target.", field="target", details={"value": target})
    handlers[target]()


@click.command("clear-cache")
@click.argument("target", default="all", type=click.Choice(("all", *CACHE_TARGETS)))
@with_appcontext
def clear_cache(target: str):
    """Clear cached Flask-Caching data.

    Defaults to ``all`` (flushes the whole configured cache backend — safe to
    run in production, since ``CACHE_KEY_PREFIX`` scopes it to QuestMaster's
    own keys). Pass a specific TARGET to clear a single cached surface instead
    (e.g. after a manual DB fix that bypassed a service's own invalidation).
    """
    clear_cache_target(target)
    click.echo(f"Cache cleared: {target}.")


@click.command("drain-discord-outbox")
@click.option(
    "--batch-size", default=200, show_default=True, help="Maximum number of tasks to run."
)
@with_appcontext
def drain_discord_outbox_command(batch_size: int):
    """Run the due Discord outbox tasks now, once.

    The scheduler drains the outbox every few seconds; this is for a process
    without it (local ``flask run`` without ``QM_RUN_SCHEDULER=1``) or for an
    operator who wants the queue flushed right away.
    """
    from core.services.discord_outbox import DiscordOutboxService

    processed = DiscordOutboxService().drain(batch_size=batch_size)
    click.echo(f"Discord tasks executed: {processed}.")


@click.command("reconcile-game-access")
@with_appcontext
def reconcile_game_access_command():
    """Compare live games' players with Discord now and queue the missing grants.

    Same check as the daily scheduler job; the grants are executed by the next
    outbox drain (``flask drain-discord-outbox`` without a scheduler).
    """
    from core.services.discord_reconcile import DiscordReconcileService

    report = DiscordReconcileService().reconcile_game_access()
    for line in report.details:
        click.echo(line)
    click.echo(
        f"Games checked: {report.checked}, grants queued: {report.granted}, "
        f"unexplained overwrites: {report.extra}, roles gone from Discord: "
        f"{report.missing_role}, skipped: {report.skipped}, "
        f"errors: {report.errors}."
    )


@click.command("purge-inactive-members")
@click.option(
    "--apply", "apply_", is_flag=True, help="Delete them (they are only listed otherwise)."
)
@click.option("--force", is_flag=True, help="Delete although abnormally many are due.")
@with_appcontext
def purge_inactive_members_command(apply_: bool, force: bool):
    """List the members inactive for three years, or delete their data (--apply).

    Same deletion as the daily scheduler job, as many at a time.
    """
    from core.services.member_purge import MemberPurgeService

    service = MemberPurgeService()
    if apply_:
        click.echo(f"Deleted: {service.purge(force=force)}.")
        return
    due = service.list_inactive()
    for user_id, last in due:
        click.echo(f"{user_id}  last active {last:%Y-%m-%d}")
    click.echo(f"Due: {len(due)}.")


@click.command("delete-member")
@click.argument("user_id")
@click.option("--apply", "apply_", is_flag=True, help="Delete them (only checked otherwise).")
@with_appcontext
def delete_member_command(user_id: str, apply_: bool):
    """Delete the data of member USER_ID (a Discord id), on their request.

    Same deletion as the inactivity purge: their infractions and archived games stay.
    """
    from core.services.member_purge import MemberPurgeService

    try:
        MemberPurgeService().delete_member(user_id, dry_run=not apply_)
    except (NotFoundError, ValidationError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo("Deleted." if apply_ else "Can be deleted: run again with --apply.")
