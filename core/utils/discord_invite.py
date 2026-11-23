"""Discord invite codes and links."""

import re

_INVITE_RE = re.compile(
    r"(?:(?:https?://)?(?:www\.)?(?:discord\.gg|discord(?:app)?\.com/invite)/)?"
    r"([A-Za-z0-9-]{2,32})/?(?:\?\S*)?",
    re.ASCII,
)


def parse_invite_code(raw: str | None) -> str | None:
    """Extract the code of a Discord invite.

    Args:
        raw: Invite code (``PQtFvW9JGE``) or link (``https://discord.gg/PQtFvW9JGE``).

    Returns:
        The invite code, or ``None`` when ``raw`` is neither.
    """
    match = _INVITE_RE.fullmatch((raw or "").strip())
    return match.group(1) if match else None


def invite_url(code: str) -> str:
    """Build the link of a Discord invite.

    Args:
        code: Invite code.

    Returns:
        The ``https://discord.gg/`` link.
    """
    return f"https://discord.gg/{code}"
