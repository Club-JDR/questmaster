import pytest

from core.exceptions import DiscordAPIError
from tests.constants import TEST_ADMIN_USER_ID
from tests.discord_live import SLUG_PREFIX

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def sent_discord_message(discord_session, test_channel_id):
    title = "Annonce de test"
    color = 39423
    embed = {
        "title": title,
        "color": color,
        "fields": [
            {"name": "Name", "value": "Mon OS"},
            {"name": "MJ", "value": "John Bob"},
            {"name": "Description", "value": "blabla"},
            {"name": "Type de session", "value": "OS", "inline": True},
            {"name": "Nombre de sessions", "value": "2", "inline": True},
        ],
        "image": {"url": "https://club-jdr.fr/wp-content/uploads/2021/12/dnd.png"},
        "footer": {},
    }
    message = discord_session.send_embed_message(embed, test_channel_id)
    yield message["id"]


def test_get_user(discord_session, bot_user_id):
    response = discord_session.get_user(bot_user_id)
    assert response["user"]["id"] == bot_user_id
    # Not its name: each environment's bot has its own ("QM dev" on the test server).
    assert response["user"]["bot"] is True


def test_send_message(discord_session, test_channel_id):
    """
    Test sending a messages to the defined test channel
    """
    content = "This is a unit test"
    response = discord_session.send_message(content, test_channel_id)
    assert response["content"] == content
    assert response["channel_id"] == test_channel_id
    # Cleanup
    discord_session.delete_message(response["id"], test_channel_id)


def test_edit_message(discord_session, test_channel_id, sent_discord_message):
    """
    Test editing previous embed message
    """
    # Embed
    title = "Annonce de test (édité)"
    color = 16766723
    embed = {
        "title": title,
        "color": color,
        "fields": [
            {"name": "Name", "value": "Mon OS"},
            {"name": "MJ", "value": "John Bob"},
            {"name": "Description", "value": "blabla"},
            {"name": "Type de session", "value": "OS", "inline": True},
            {"name": "Nombre de sessions", "value": "2", "inline": True},
        ],
        "image": {"url": "https://club-jdr.fr/wp-content/uploads/2021/12/dnd.png"},
        "footer": {},
    }
    response = discord_session.edit_embed_message(sent_discord_message, embed, test_channel_id)
    assert response["channel_id"] == test_channel_id
    assert response["embeds"][0]["title"] == title
    assert response["embeds"][0]["color"] == color


def test_pin_message(discord_session, test_channel_id, sent_discord_message):
    """
    Test pin previous embed message
    """
    response = discord_session.pin_message(sent_discord_message, test_channel_id)
    assert response == {}


def test_delete_message(discord_session, test_channel_id, sent_discord_message):
    """
    Test deleting previous embed message
    """
    response = discord_session.delete_message(sent_discord_message, test_channel_id)
    assert response == {}


def test_role_workflow(discord_session, bot_user_id):
    """
    Test creating a role, assigning it to a know user (the bot id), removing the role from the user and finally deleting the role
    """
    role_name = SLUG_PREFIX + "role"
    permissions = "3072"
    color = 15844367
    # Role creation
    response = discord_session.create_role(role_name, permissions, color)
    role_id = response["id"]
    assert role_name == response["name"]
    assert permissions == response["permissions"]
    assert color == response["color"]
    # Role details
    response = discord_session.get_role(role_id)
    assert role_name == response["name"]
    assert permissions == response["permissions"]
    assert color == response["color"]
    # Role attribution
    response = discord_session.add_role_to_user(bot_user_id, role_id)
    assert response == {}
    # Role de-attribution
    response = discord_session.remove_role_from_user(bot_user_id, role_id)
    assert response == {}
    # Role deletion
    response = discord_session.delete_role(role_id)
    assert response == {}
    # Role should not exist
    with pytest.raises(DiscordAPIError):
        discord_session.get_role(role_id)


def test_channel_workflow(discord_session, oneshot_channel):
    """
    Test creating and deleting a channel
    """
    role_name = SLUG_PREFIX + "role"
    permissions = "3072"
    gm_id = TEST_ADMIN_USER_ID
    color = 15844367
    # Role creation
    response = discord_session.create_role(role_name, permissions, color)
    role_id = response["id"]
    assert role_name == response["name"]
    assert permissions == response["permissions"]
    assert color == response["color"]
    channel_name = SLUG_PREFIX + "channel"
    # Channel creation
    response = discord_session.create_channel(channel_name, oneshot_channel.id, role_id, gm_id)
    channel_id = response["id"]
    assert len(response["permission_overwrites"]) == 3
    assert any(role_id in permission["id"] for permission in response["permission_overwrites"])
    assert any(gm_id in permission["id"] for permission in response["permission_overwrites"])
    assert response["name"] == channel_name
    assert response["parent_id"] == oneshot_channel.id
    # Channel details
    response = discord_session.get_channel(channel_id)
    assert response["name"] == channel_name
    assert response["parent_id"] == oneshot_channel.id
    # Channel deletion
    response = discord_session.delete_channel(channel_id)
    assert response["id"] == channel_id
    # Role deletion
    response = discord_session.delete_role(role_id)
    assert response == {}
