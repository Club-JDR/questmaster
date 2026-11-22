"""The guided-tour hints endpoints: GET /users/me/hints/, POST /users/me/hints/<hint>/."""


class TestMyHints:
    """Tests for the caller's seen hints."""

    def test_requires_auth(self, api_client):
        """Anonymous callers are refused."""
        assert api_client.get("/api/v1/users/me/hints/").status_code == 403

    def test_lists_then_records_a_hint(self, api_client, auth_headers_user, db_session):
        """A hint is recorded by POST and listed by GET, once."""
        base = "/api/v1/users/me/hints/"
        assert api_client.get(base, headers=auth_headers_user).get_json() == {"seen": []}

        response = api_client.post(f"{base}first_visit/", headers=auth_headers_user)
        assert response.status_code == 200
        assert response.get_json() == {"seen": ["first_visit"]}

        response = api_client.post(f"{base}first_visit/", headers=auth_headers_user)
        assert response.get_json() == {"seen": ["first_visit"]}

    def test_an_unknown_hint_is_a_bad_request(self, api_client, auth_headers_user, db_session):
        """An unknown hint name is refused with a 400."""
        response = api_client.post("/api/v1/users/me/hints/nope/", headers=auth_headers_user)
        assert response.status_code == 400
