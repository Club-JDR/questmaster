"""Tests for the demo dashboard (the dashboard tour's page).

The real dashboard (``/``) is a Vue front page: its data comes from
``/api/v1/dashboard/open-games/`` and ``/api/v1/users/me/dashboard/``
(``tests/api/test_dashboard.py``).
"""


class TestDemoDashboard:
    """GET /demo/tableau-de-bord/ — inline panels from fake data predating periods."""

    def test_renders_the_tour_targets(self, client, db_session):
        body = client.get("/demo/tableau-de-bord/").data.decode()

        for target in ("agenda-heading", "stats-heading", "open-heading"):
            assert f'id="{target}"' in body
        assert "Mes statistiques" in body
        assert "Rythme (par mois)" in body
        # No period switcher: the inline demo panels have nothing to re-fetch.
        assert "data-stats-period" not in body
