"""What the ``integration`` tests create on the live Discord test server, and its cleanup.

Every channel, category and role they create carries this run's tag, so a run only
deletes its own (another CI run may be using the same server). The session fixture
``clean_live_discord`` (``tests/conftest.py``) deletes them at the end, pass or fail, and
first sweeps what an interrupted run left: anything of ours older than
:data:`LEFTOVER_AGE`. Messages outside the created channels may stay.
"""

import re
import uuid
from datetime import UTC, datetime, timedelta

from config.constants import DISCORD_CHANNEL_TYPE_CATEGORY
from core.exceptions import DiscordAPIError

#: This run's tag.
RUN = uuid.uuid4().hex[:6]
#: Start of the name of a category, or of a game's title (its role and channel follow its slug).
PREFIX = f"E2E QM {RUN} "
#: Start of the name of a text channel or a role.
SLUG_PREFIX = f"e2e-qm-{RUN}-"
#: Longer than any run.
LEFTOVER_AGE = timedelta(hours=2)
_OURS = re.compile(r"(?:PJ_)?e2e[ -]qm[ -]([0-9a-f]{6})[ -]", re.IGNORECASE)
_DISCORD_EPOCH_MS = 1420070400000


def _created_at(snowflake: str) -> datetime:
    milliseconds = (int(snowflake) >> 22) + _DISCORD_EPOCH_MS
    return datetime.fromtimestamp(milliseconds / 1000, UTC)


def _is_mine(row: dict) -> bool:
    match = _OURS.match(row["name"])
    return match is not None and match[1].lower() == RUN


def _is_leftover(row: dict) -> bool:
    return (
        _OURS.match(row["name"]) is not None
        and _created_at(row["id"]) < datetime.now(UTC) - LEFTOVER_AGE
    )


def _delete(action, row_id: str) -> None:
    try:
        action(row_id)
    except DiscordAPIError as error:
        if error.status_code != 404:  # already gone is fine
            raise


def _delete_matching(discord, is_ours) -> None:
    channels = [c for c in discord.list_guild_channels() if is_ours(c)]
    # A category goes after the channels it holds.
    for channel in sorted(channels, key=lambda c: c["type"] == DISCORD_CHANNEL_TYPE_CATEGORY):
        _delete(discord.delete_channel, channel["id"])
    for role in discord.list_roles():
        if is_ours(role):
            _delete(discord.delete_role, role["id"])


def sweep_leftovers(discord) -> None:
    """Delete what an interrupted run left on the server.

    Args:
        discord: Live Discord client.
    """
    _delete_matching(discord, _is_leftover)


def sweep_run(discord) -> None:
    """Delete everything this run created on the server.

    Args:
        discord: Live Discord client.
    """
    _delete_matching(discord, _is_mine)
