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


# The keys, referenced by the decorators and `has_permission` calls: never a
# literal elsewhere, so a renamed key fails at import rather than silently.
USERS_VIEW = "users.view"
USERS_MANAGE = "users.manage"
VTT_MANAGE = "vtt.manage"
SYSTEM_MANAGE = "system.manage"
TROPHY_MANAGE = "trophy.manage"
CHANNEL_MANAGE = "channel.manage"
SPECIAL_EVENT_MANAGE = "special_event.manage"
MODERATION_MANAGE = "moderation.manage"
GRATITUDE_MANAGE = "gratitude.manage"
GAME_EVENT_VIEW = "game_event.view"
APP_LOG_VIEW = "app_log.view"
DISCORD_SEND = "discord.send"
DISCORD_TASK_MANAGE = "discord_task.manage"
SITE_EDIT = "site.edit"
SITE_PUBLISH = "site.publish"
MEDIA_UPLOAD = "media.upload"
MEMBERSHIP_VIEW = "membership.view"
MEMBERSHIP_MANAGE = "membership.manage"
MEMBER_WELCOME = "member.welcome"
GM_ROLE_GRANT = "gm_role.grant"
HELP_MANAGE = "help.manage"
RULES_MANAGE = "rules.manage"

PERMISSIONS: list[Permission] = [
    Permission(USERS_VIEW, "Consulter les utilisateurs", "admin.list_users"),
    Permission(USERS_MANAGE, "Modifier les utilisateurs", "admin.list_users"),
    Permission(VTT_MANAGE, "Gérer les VTTs", "admin.list_vtts"),
    Permission(SYSTEM_MANAGE, "Gérer les systèmes", "admin.list_systems"),
    Permission(TROPHY_MANAGE, "Gérer les badges", "admin.list_trophies"),
    Permission(CHANNEL_MANAGE, "Gérer les catégories de salons", "admin.list_channels"),
    Permission(SPECIAL_EVENT_MANAGE, "Gérer les événements", "admin.list_special_events"),
    Permission(MODERATION_MANAGE, "Gérer la modération", "admin.list_infractions"),
    Permission(
        GRATITUDE_MANAGE, "Gérer les lettres de gratitude", "admin.list_gratitude_campaigns"
    ),
    Permission(GAME_EVENT_VIEW, "Consulter l'audit des annonces", "admin.list_game_events"),
    Permission(APP_LOG_VIEW, "Consulter les journaux applicatifs", "admin.list_app_logs"),
    Permission(DISCORD_SEND, "Envoyer des messages Discord", "admin.list_discord_messages"),
    Permission(DISCORD_TASK_MANAGE, "Gérer la file d'envoi Discord", "admin.list_discord_tasks"),
    Permission(SITE_EDIT, "Rédiger le contenu du site (brouillons)", "admin.list_pages"),
    Permission(SITE_PUBLISH, "Publier le contenu du site", "admin.list_pages"),
    Permission(MEDIA_UPLOAD, "Gérer la médiathèque", "admin.list_media"),
    Permission(MEMBERSHIP_VIEW, "Consulter les adhésions", "admin.list_memberships"),
    Permission(MEMBERSHIP_MANAGE, "Gérer les adhésions et les formules", "admin.list_memberships"),
    Permission(
        MEMBER_WELCOME, "Accueillir les membres (rôle joueur, tranche d'âge)", "admin.list_users"
    ),
    Permission(GM_ROLE_GRANT, "Donner le rôle MJ", "admin.list_users"),
    Permission(HELP_MANAGE, "Gérer l'aide (FAQ, réglages de la recherche)", "admin.list_help"),
    Permission(RULES_MANAGE, "Rédiger et publier le règlement", "admin.list_rules"),
]

PERMISSION_KEYS: frozenset[str] = frozenset(p.key for p in PERMISSIONS)
