"""Tests for non-game view endpoints (the Discord commands help).

The calendar page is on the Vue front now (``tests/views/test_front.py``, ``e2e/``).
"""

import pytest

pytestmark = pytest.mark.integration


# -- Discord commands help --------------------------------------------------


class TestDiscordCommandsHelp:
    """GET /aide/commandes-discord/ — Discord slash command reference page."""

    def test_lists_mon_agenda_command(self, client):
        response = client.get("/aide/commandes-discord/")
        assert response.status_code == 200
        assert "/mon-agenda" in response.get_data(as_text=True)
