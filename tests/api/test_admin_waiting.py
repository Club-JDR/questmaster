"""What waits for an admin: /admin/waiting/"""

from core.services.permission import PermissionService
from tests.constants import TEST_REGULAR_USER_ID

URL = "/api/v1/admin/waiting/"
KEYS = {
    "todos_mine",
    "todos_unassigned",
    "decisions_to_vote",
    "projects_to_answer",
    "letters_to_moderate",
    "discord_tasks_failed",
    "infractions_recent",
}


def test_needs_a_login(api_client):
    assert api_client.get(URL).status_code == 403


def test_gives_an_admin_every_count(admin_api):
    client, headers = admin_api
    body = client.get(URL, headers=headers).get_json()
    assert set(body) == KEYS
    assert all(isinstance(value, int) for value in body.values())


def test_gives_a_member_only_the_counts_of_their_sections(api_client, player_headers):
    assert set(api_client.get(URL, headers=player_headers).get_json().values()) == {None}

    PermissionService().grant("discord_task.manage", "user", TEST_REGULAR_USER_ID)
    body = api_client.get(URL, headers=player_headers).get_json()
    assert {key for key, value in body.items() if value is not None} == {"discord_tasks_failed"}
