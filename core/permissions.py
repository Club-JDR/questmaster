"""Static catalog of grantable admin permissions (RBAC capability registry).

Permissions form a fixed catalog defined in code (stable keys the enforcement
decorators reference), while the *grants* (who holds what) live in the database.
This keeps route decorators referencing compile-time constants rather than
DB-resolved strings. Managing the grants is no capability: whoever could grant
could grant themselves anything, so it is the admins' alone.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Permission:
    """A grantable capability.

    Attributes:
        key: Stable identifier referenced by ``require_permission`` decorators.
        label: French label shown in the admin permissions UI.
        section: Admin endpoint this capability unlocks (for nav filtering).
    """

    key: str
    label: str
    section: str


PERMISSIONS: list[Permission] = [
    Permission("users.view", "Consulter les utilisateurs", "admin.list_users"),
    Permission("users.manage", "Modifier les utilisateurs", "admin.list_users"),
    Permission("vtt.manage", "Gérer les VTTs", "admin.list_vtts"),
    Permission("system.manage", "Gérer les systèmes", "admin.list_systems"),
    Permission("trophy.manage", "Gérer les badges", "admin.list_trophies"),
    Permission("channel.manage", "Gérer les catégories de salons", "admin.list_channels"),
    Permission("special_event.manage", "Gérer les événements", "admin.list_special_events"),
    Permission("moderation.manage", "Gérer la modération", "admin.list_infractions"),
    Permission(
        "gratitude.manage", "Gérer les lettres de gratitude", "admin.list_gratitude_campaigns"
    ),
    Permission("game_event.view", "Consulter l'audit des annonces", "admin.list_game_events"),
    Permission("app_log.view", "Consulter les journaux applicatifs", "admin.list_app_logs"),
    Permission("discord.send", "Envoyer des messages Discord", "admin.list_discord_messages"),
    Permission("discord_task.manage", "Gérer les tâches Discord", "admin.list_discord_tasks"),
    Permission("site.edit", "Rédiger le contenu du site (brouillons)", "admin.list_pages"),
    Permission("site.publish", "Publier le contenu du site", "admin.list_pages"),
    Permission("media.upload", "Gérer la médiathèque", "admin.list_media"),
    Permission("membership.view", "Consulter les adhésions", "admin.list_memberships"),
    Permission(
        "membership.manage", "Gérer les adhésions et les formules", "admin.list_memberships"
    ),
]

PERMISSION_KEYS: frozenset[str] = frozenset(p.key for p in PERMISSIONS)
