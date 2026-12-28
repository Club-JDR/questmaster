"""What the bot writes of an infraction in its post of the moderation forum.

The witnesses cannot see that forum: the message names the severity, the article breached and
how, the admin who recorded it and the reason, and leads to the member's history on QuestMaster.
Nobody is notified by its mentions.
"""

from config.constants import DISCORD_MESSAGE_MAX_LENGTH
from config.settings import Settings
from core.models import Infraction
from core.utils.discord_components import clip
from core.utils.rules_message import article_name


def infraction_history_url(infraction: Infraction) -> str:
    """The address of the warned member's history on QuestMaster.

    Args:
        infraction: The infraction.

    Returns:
        The admin page of their infractions.
    """
    return f"{Settings.QUESTMASTER_BASE_URL}/admin/infractions/user/{infraction.user_id}"


def infraction_message(
    infraction: Infraction, cited: tuple[str, int, dict] | None, breach: dict | None
) -> dict:
    """The bot's message reporting an infraction in its post, as the infraction now is.

    Args:
        infraction: The infraction.
        cited: The article breached as it then read (``document``, ``number``, snapshot), or
            None (an old infraction keeps the text typed then).
        breach: How, a breach of its sanctions table, or None.

    Returns:
        Its ``content`` (the reason quoted) and ``allowed_mentions`` (none).
    """
    admin = f" par <@{infraction.admin_id}>" if infraction.admin_id else ""
    lines = [f"Infraction enregistrée dans QuestMaster{admin} : **{infraction.severity_label}**"]
    article = article_name(*cited) if cited else infraction.rule_article
    if article:
        lines.append(f"**Article :** {article}")
    if breach:
        lines.append(f"**Manquement :** {breach['label']}")
    head = "\n".join(lines)
    link = f"[Voir son historique dans QM]({infraction_history_url(infraction)})"
    # The reason is cut, never the head nor the link (« > » and line breaks counted).
    room = DISCORD_MESSAGE_MAX_LENGTH - len(head) - len(link) - 2
    reason = clip(infraction.reason, max(room // 2, 1))
    quote = "\n".join(f"> {line}" for line in reason.splitlines())
    return {"content": f"{head}\n{quote}\n{link}", "allowed_mentions": {"parse": []}}
