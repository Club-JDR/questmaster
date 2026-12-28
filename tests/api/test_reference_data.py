"""Tests for the reference data API endpoints (systems, VTTs, special events)."""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from core.exceptions import NotFoundError


class TestListSystems:
    """Tests for GET /api/v1/systems/."""

    @patch("qm.api.reference_data.system_service")
    def test_is_public(self, mock_service, api_client):
        """Anonymous callers get the list, as on the public /systemes/ page."""
        mock_service.get_all_data.return_value = []
        response = api_client.get("/api/v1/systems/")
        assert response.status_code == 200

    @patch("qm.api.reference_data.system_service")
    def test_returns_list(self, mock_service, api_client, auth_headers_user):
        """Returns JSON list of systems."""
        mock_service.get_all_data.return_value = []
        response = api_client.get("/api/v1/systems/", headers=auth_headers_user)
        assert response.status_code == 200
        assert response.get_json() == []
        mock_service.get_all_data.assert_called_once()

    @patch("qm.api.reference_data.system_service")
    def test_returns_system_data(self, mock_service, api_client, auth_headers_user):
        """Returns serialised system objects."""
        system = {"id": 1, "name": "D&D 5e", "icon": None}
        mock_service.get_all_data.return_value = [system]

        response = api_client.get("/api/v1/systems/", headers=auth_headers_user)
        assert response.status_code == 200
        data = response.get_json()
        assert len(data) == 1
        assert data[0]["name"] == "D&D 5e"


class TestGetSystem:
    """Tests for GET /api/v1/systems/<id>/."""

    @patch("qm.api.reference_data.system_service")
    def test_returns_system(self, mock_service, api_client):
        """Returns a single system by ID, to anonymous callers too."""
        system = MagicMock(description=None)
        system.to_dict.return_value = {"id": 1, "name": "D&D 5e", "icon": None}
        mock_service.get_by_id.return_value = system

        response = api_client.get("/api/v1/systems/1/")
        assert response.status_code == 200
        data = response.get_json()
        assert data["id"] == 1
        assert data["description_html"] is None
        mock_service.get_by_id.assert_called_once_with(1)

    @patch("qm.api.reference_data.system_service")
    def test_renders_the_description(self, mock_service, api_client):
        """The Markdown description comes rendered and sanitized, as on the Jinja page."""
        source = "Enquêtes **horrifiques** <script>alert(1)</script>"
        system = MagicMock(description=source)
        system.to_dict.return_value = {"id": 1, "name": "CoC", "description": source}
        mock_service.get_by_id.return_value = system

        html = api_client.get("/api/v1/systems/1/").get_json()["description_html"]
        assert "<strong>horrifiques</strong>" in html
        assert "<script>" not in html

    @patch("qm.api.reference_data.system_service")
    def test_not_found(self, mock_service, api_client, auth_headers_user):
        """Returns 404 for non-existent system."""
        mock_service.get_by_id.side_effect = NotFoundError(
            "System not found", resource_type="System", resource_id=999
        )
        response = api_client.get("/api/v1/systems/999/", headers=auth_headers_user)
        assert response.status_code == 404


class TestGetSystemMatchmaking:
    """Tests for GET /api/v1/systems/<id>/matchmaking/ (the system page's lists)."""

    @staticmethod
    def _user(name):
        user = MagicMock()
        user.to_public_dict.return_value = {"id": name, "name": name, "avatar": "/a.webp"}
        return user

    @patch("qm.api.reference_data.system_service")
    def test_anonymous_gets_public_users(self, mock_service, api_client):
        """Lists carry public user fields; an anonymous caller has no interests."""
        mock_service.get_public_page.return_value = {
            "system": MagicMock(),
            "gm_history": [self._user("Notsag")],
            "gms_interested": [],
            "players_interested": [MagicMock(user=self._user("Jadow"))],
            "my_interests": {},
            "activity": {"windows": [], "last_session": None},
        }

        response = api_client.get("/api/v1/systems/3/matchmaking/")

        assert response.status_code == 200
        assert response.get_json() == {
            "gm_history": [{"id": "Notsag", "name": "Notsag", "avatar": "/a.webp"}],
            "gms_interested": [],
            "players_interested": [{"id": "Jadow", "name": "Jadow", "avatar": "/a.webp"}],
            "my_interests": {"player": False, "gm": False},
            "activity": {"windows": [], "last_session": None},
        }
        mock_service.get_public_page.assert_called_once_with(3, None)

    @patch("qm.api.reference_data.system_service")
    def test_caller_interests(self, mock_service, api_client, auth_headers_user):
        """A logged-in caller gets their own declared interests."""
        mock_service.get_public_page.return_value = {
            "system": MagicMock(),
            "gm_history": [],
            "gms_interested": [],
            "players_interested": [],
            "my_interests": {"player": True, "gm": False},
            "activity": {"windows": [], "last_session": None},
        }

        data = api_client.get(
            "/api/v1/systems/3/matchmaking/", headers=auth_headers_user
        ).get_json()

        assert data["my_interests"] == {"player": True, "gm": False}
        assert mock_service.get_public_page.call_args.args[1] is not None

    @patch("qm.api.reference_data.system_service")
    def test_activity(self, mock_service, api_client):
        """The activity's counts pass through; the last session is an ISO date."""
        window = {"period": "quarter", "oneshots": 2, "campaigns": 1, "sessions": 4, "players": 7}
        mock_service.get_public_page.return_value = {
            "system": MagicMock(),
            "gm_history": [],
            "gms_interested": [],
            "players_interested": [],
            "my_interests": {},
            "activity": {
                "windows": [window],
                "last_session": datetime(2026, 12, 5, 19, tzinfo=timezone.utc),
            },
        }

        data = api_client.get("/api/v1/systems/3/matchmaking/").get_json()

        assert data["activity"] == {
            "windows": [window],
            "last_session": "2026-12-05T19:00:00+00:00",
        }

    @patch("qm.api.reference_data.system_service")
    def test_not_found(self, mock_service, api_client):
        mock_service.get_public_page.side_effect = NotFoundError(
            "System not found", resource_type="System", resource_id=9
        )
        assert api_client.get("/api/v1/systems/9/matchmaking/").status_code == 404


class TestGetSystemRunHistory:
    """Tests for GET /api/v1/systems/<id>/run-history/."""

    def test_requires_auth(self, api_client):
        """Endpoint requires authentication."""
        response = api_client.get("/api/v1/systems/1/run-history/")
        assert response.status_code == 403

    @patch("qm.api.reference_data.system_service")
    def test_returns_gm_history(self, mock_service, api_client, auth_headers_user):
        """Returns the public fields of the users who have GMed this system."""
        from unittest.mock import MagicMock

        user = MagicMock()
        user.to_public_dict.return_value = {"id": "1", "name": "Historic GM"}
        mock_service.get_run_history.return_value = [user]

        response = api_client.get("/api/v1/systems/1/run-history/", headers=auth_headers_user)
        assert response.status_code == 200
        data = response.get_json()
        assert data[0]["name"] == "Historic GM"
        mock_service.get_run_history.assert_called_once_with(1)

    @patch("qm.api.reference_data.system_service")
    def test_not_found(self, mock_service, api_client, auth_headers_user):
        """Returns 404 for non-existent system."""
        mock_service.get_run_history.side_effect = NotFoundError(
            "System not found", resource_type="System", resource_id=999
        )
        response = api_client.get("/api/v1/systems/999/run-history/", headers=auth_headers_user)
        assert response.status_code == 404


class TestListSystemInterests:
    """Tests for GET /api/v1/systems/<id>/interests/."""

    def test_requires_auth(self, api_client):
        """Endpoint requires authentication."""
        response = api_client.get("/api/v1/systems/1/interests/?role=player")
        assert response.status_code == 403

    @patch("qm.api.reference_data.system_service")
    def test_returns_interested_users(self, mock_service, api_client, auth_headers_user):
        """Returns the public fields of the users interested in the given role."""
        from unittest.mock import MagicMock

        interest = MagicMock()
        interest.user.to_public_dict.return_value = {"id": "1", "name": "Interested Player"}
        mock_service.get_interested.return_value = [interest]

        response = api_client.get(
            "/api/v1/systems/1/interests/?role=player", headers=auth_headers_user
        )
        assert response.status_code == 200
        data = response.get_json()
        assert data[0]["name"] == "Interested Player"
        mock_service.get_interested.assert_called_once_with(1, "player")

    @patch("qm.api.reference_data.system_service")
    def test_invalid_role(self, mock_service, api_client, auth_headers_user):
        """An unrecognised role is rejected by the service and surfaces as 400."""
        from core.exceptions import ValidationError

        mock_service.get_interested.side_effect = ValidationError(
            "Invalid interest role.", field="role"
        )
        response = api_client.get(
            "/api/v1/systems/1/interests/?role=spectator", headers=auth_headers_user
        )
        assert response.status_code == 400


class TestToggleSystemInterest:
    """Tests for POST /api/v1/systems/<id>/interests/."""

    def test_requires_auth(self, api_client):
        """Endpoint requires authentication."""
        response = api_client.post("/api/v1/systems/1/interests/", json={"role": "player"})
        assert response.status_code == 403

    @patch("qm.api.reference_data.system_service")
    def test_player_can_toggle_player_interest(self, mock_service, api_client, auth_headers_user):
        """A regular user can toggle their own player interest."""
        mock_service.toggle_interest.return_value = True

        response = api_client.post(
            "/api/v1/systems/1/interests/", json={"role": "player"}, headers=auth_headers_user
        )
        assert response.status_code == 200
        assert response.get_json() == {"added": True}

    @patch("qm.api.reference_data.system_service")
    def test_non_gm_cannot_toggle_gm_interest(self, mock_service, api_client, auth_headers_user):
        """A non-GM user is rejected when declaring GM interest."""
        response = api_client.post(
            "/api/v1/systems/1/interests/", json={"role": "gm"}, headers=auth_headers_user
        )
        assert response.status_code == 403
        mock_service.toggle_interest.assert_not_called()

    @patch("qm.api.reference_data.system_service")
    def test_gm_can_toggle_gm_interest(self, mock_service, api_client, auth_headers_gm):
        """A GM-flagged user can declare GM interest."""
        mock_service.toggle_interest.return_value = False

        response = api_client.post(
            "/api/v1/systems/1/interests/", json={"role": "gm"}, headers=auth_headers_gm
        )
        assert response.status_code == 200
        assert response.get_json() == {"added": False}


class TestListVtts:
    """Tests for GET /api/v1/vtts/."""

    @patch("qm.api.reference_data.vtt_service")
    def test_is_public(self, mock_service, api_client):
        """Anonymous callers get the list, as on the public /vtts/ page."""
        mock_service.get_all_data.return_value = []
        response = api_client.get("/api/v1/vtts/")
        assert response.status_code == 200

    @patch("qm.api.reference_data.vtt_service")
    def test_returns_list(self, mock_service, api_client, auth_headers_user):
        """Returns JSON list of VTTs."""
        mock_service.get_all_data.return_value = []
        response = api_client.get("/api/v1/vtts/", headers=auth_headers_user)
        assert response.status_code == 200
        assert response.get_json() == []


class TestGetVtt:
    """Tests for GET /api/v1/vtts/<id>/."""

    @patch("qm.api.reference_data.vtt_service")
    def test_returns_vtt(self, mock_service, api_client, auth_headers_user):
        """Returns a single VTT by ID."""
        from unittest.mock import MagicMock

        vtt = MagicMock()
        vtt.to_dict.return_value = {"id": 1, "name": "Foundry VTT", "icon": None}
        mock_service.get_by_id.return_value = vtt

        response = api_client.get("/api/v1/vtts/1/", headers=auth_headers_user)
        assert response.status_code == 200
        assert response.get_json()["name"] == "Foundry VTT"

    @patch("qm.api.reference_data.vtt_service")
    def test_not_found(self, mock_service, api_client, auth_headers_user):
        """Returns 404 for non-existent VTT."""
        mock_service.get_by_id.side_effect = NotFoundError(
            "Vtt not found", resource_type="Vtt", resource_id=999
        )
        response = api_client.get("/api/v1/vtts/999/", headers=auth_headers_user)
        assert response.status_code == 404


class TestListSpecialEvents:
    """Tests for GET /api/v1/special-events/."""

    @patch("qm.api.reference_data.special_event_service")
    def test_is_public(self, mock_service, api_client):
        """Anonymous callers are served (the nav lists active events to everyone)."""
        mock_service.get_all.return_value = []
        response = api_client.get("/api/v1/special-events/")
        assert response.status_code == 200

    @patch("qm.api.reference_data.special_event_service")
    def test_returns_all(self, mock_service, api_client, auth_headers_user):
        """Returns all special events by default."""
        mock_service.get_all.return_value = []
        response = api_client.get("/api/v1/special-events/", headers=auth_headers_user)
        assert response.status_code == 200
        mock_service.get_all.assert_called_once_with(active_only=False)

    @patch("qm.api.reference_data.special_event_service")
    def test_active_only_filter(self, mock_service, api_client, auth_headers_user):
        """Passing active=true filters to active events only."""
        mock_service.get_all.return_value = []
        response = api_client.get("/api/v1/special-events/?active=true", headers=auth_headers_user)
        assert response.status_code == 200
        mock_service.get_all.assert_called_once_with(active_only=True)


class TestGetSpecialEvent:
    """Tests for GET /api/v1/special-events/<id>/."""

    @patch("qm.api.reference_data.special_event_service")
    def test_returns_event(self, mock_service, api_client, auth_headers_user):
        """Returns a single special event by ID."""
        from unittest.mock import MagicMock

        event = MagicMock()
        event.to_dict.return_value = {
            "id": 1,
            "name": "Halloween",
            "emoji": None,
            "color": None,
            "active": True,
        }
        mock_service.get_by_id.return_value = event

        response = api_client.get("/api/v1/special-events/1/", headers=auth_headers_user)
        assert response.status_code == 200
        assert response.get_json()["name"] == "Halloween"

        # Public, like the event's game list.
        assert api_client.get("/api/v1/special-events/1/").status_code == 200

    @patch("qm.api.reference_data.special_event_service")
    def test_not_found(self, mock_service, api_client, auth_headers_user):
        """Returns 404 for non-existent special event."""
        mock_service.get_by_id.side_effect = NotFoundError(
            "SpecialEvent not found", resource_type="SpecialEvent", resource_id=999
        )
        response = api_client.get("/api/v1/special-events/999/", headers=auth_headers_user)
        assert response.status_code == 404
