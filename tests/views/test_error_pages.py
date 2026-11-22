def test_404(client):
    response = client.get("/404/")
    assert response.status_code == 404


def test_403(client):
    response = client.get("/admin/site/pages/")
    assert response.status_code == 403


def test_403_returns_json_when_requested(client):
    response = client.get("/admin/site/pages/", headers={"Accept": "application/json"})
    assert response.status_code == 403
    data = response.get_json()
    assert data["code"] == "UNAUTHORIZED"
    assert "error" in data


def test_403_admin_model_view_returns_json(client):
    with client.session_transaction() as sess:
        sess["user_id"] = "some_user"
        sess["is_admin"] = False

    response = client.get("/admin/site/pages/", headers={"Accept": "application/json"})
    assert response.status_code == 403
    data = response.get_json()
    assert data["code"] == "UNAUTHORIZED"
