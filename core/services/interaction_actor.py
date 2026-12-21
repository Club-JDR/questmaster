"""Who clicks a button, sends a form or runs an admins' command on Discord."""

from config.constants import USER_PLACEHOLDER_NAME
from core.services.setting import SettingsService
from core.services.user import UserService


def is_admin_interaction(payload: dict) -> bool:
    """Whether an interaction comes from an admin, by the roles Discord signs with it.

    Args:
        payload: The (signature-checked) interaction from Discord.

    Returns:
        True if so; never while no admin role is set.
    """
    role_id = SettingsService().get("DISCORD_ADMIN_ROLE_ID")
    return bool(role_id) and role_id in ((payload.get("member") or {}).get("roles") or [])


def interaction_actor_id(users: UserService, payload: dict) -> str:
    """Id of the person acting, their account created if needed.

    Whether they hold the admin role is noted on the way (``User.admin_seen``): Discord signs
    their roles with the interaction.

    Args:
        users: The users' service.
        payload: The interaction from Discord.

    Returns:
        Their id.
    """
    member = payload["member"]["user"]
    user = users.get_or_create(
        str(member["id"]),
        name=member.get("global_name") or member.get("username") or USER_PLACEHOLDER_NAME,
        username=member.get("username"),
    )[0]
    user.admin_seen = is_admin_interaction(payload)
    users.record_activity(user)
    return user.id
