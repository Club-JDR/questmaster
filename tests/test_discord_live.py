"""The cleanup of the live Discord test server (``tests/discord_live.py``), on a mock."""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from core.exceptions import DiscordAPIError
from tests.discord_live import PREFIX, RUN, SLUG_PREFIX, sweep_leftovers, sweep_run

TEXT, CATEGORY = 0, 4


def _snowflake(age: timedelta, number: int) -> str:
    milliseconds = int((datetime.now(UTC) - age).timestamp() * 1000) - 1420070400000
    return str((milliseconds << 22) + number)


NOW, OLD = timedelta(minutes=1), timedelta(days=1)
MY_CATEGORY = {"id": _snowflake(NOW, 1), "name": PREFIX + "one-shots 1", "type": CATEGORY}
MY_CHANNEL = {"id": _snowflake(NOW, 2), "name": SLUG_PREFIX + "partie-par-x", "type": TEXT}
OTHER_RUN = {"id": _snowflake(NOW, 3), "name": "e2e-qm-000000-partie", "type": TEXT}
OLD_RUN = {"id": _snowflake(OLD, 4), "name": "e2e-qm-000001-partie", "type": TEXT}
OLD_MEMBERS = {"id": _snowflake(OLD, 5), "name": "e2e-qm-le-vrai-salon", "type": TEXT}
MY_ROLE = {"id": _snowflake(NOW, 6), "name": f"PJ_{SLUG_PREFIX}partie-par-x"}
OLD_ROLE = {"id": _snowflake(OLD, 7), "name": "PJ_e2e-qm-000001-partie"}
REAL_ROLE = {"id": _snowflake(OLD, 8), "name": "PJ_la-necropole-par-notsag"}


@pytest.fixture
def discord():
    client = MagicMock()
    client.list_guild_channels.return_value = [
        MY_CATEGORY,
        MY_CHANNEL,
        OTHER_RUN,
        OLD_RUN,
        OLD_MEMBERS,
    ]
    client.list_roles.return_value = [MY_ROLE, OLD_ROLE, REAL_ROLE]
    return client


def _deleted(action) -> list[str]:
    return [call.args[0] for call in action.call_args_list]


def test_the_end_of_a_run_deletes_its_own_only(discord):
    assert RUN not in ("000000", "000001")
    sweep_run(discord)
    assert _deleted(discord.delete_channel) == [MY_CHANNEL["id"], MY_CATEGORY["id"]]
    assert _deleted(discord.delete_role) == [MY_ROLE["id"]]


def test_the_startup_sweep_deletes_old_leftovers_only(discord):
    sweep_leftovers(discord)
    assert _deleted(discord.delete_channel) == [OLD_RUN["id"]]
    assert _deleted(discord.delete_role) == [OLD_ROLE["id"]]


def test_already_gone_is_fine_and_a_refusal_is_not(discord):
    discord.delete_channel.side_effect = DiscordAPIError("Unknown Channel", status_code=404)
    sweep_run(discord)
    discord.delete_channel.side_effect = DiscordAPIError("Forbidden", status_code=403)
    with pytest.raises(DiscordAPIError):
        sweep_run(discord)
