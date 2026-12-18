"""Tests for HomeContentService (the public site's home page texts)."""

from unittest.mock import patch

import pytest

from core.exceptions import NotFoundError, ValidationError
from core.extensions import db
from core.models import AppSetting
from core.services.home_content import (
    ASSOCIATION_TEXT_WITH_DONATION,
    HOME_FIELDS,
    HOME_TEXT_MAX,
    HOME_TEXTS,
    HOME_TITLE_MAX,
    HOME_TITLES,
    HomeContentService,
)

DONATION_URL = "https://www.helloasso.com/associations/club-jdr/formulaires/1"


@pytest.fixture(autouse=True)
def clean_app_settings(db_session):
    """The fields have fixed keys: start without any, leave none."""
    db_session.query(AppSetting).delete()
    db_session.commit()
    yield
    db_session.query(AppSetting).delete()
    db_session.commit()


@pytest.fixture(autouse=True)
def purge():
    with patch("core.services.home_content.ShowcaseService.purge_site_pages") as mock:
        yield mock


def test_defaults(db_session):
    assert HomeContentService().get() == {**HOME_TITLES, **HOME_TEXTS, "donation_url": None}


def test_update_changes_only_what_is_sent(db_session, purge):
    service = HomeContentService()
    with patch.object(db.session, "commit", wraps=db.session.commit) as commit:
        service.update(
            {"hero_title": "  Jouez\n *ensemble* ", "hero_text": " **Oui**\r\n\r\nNon "}
        )
    commit.assert_called_once()
    purge.assert_called_once()

    home = service.get()
    assert home["hero_title"] == "Jouez *ensemble*"
    assert home["hero_text"] == "**Oui**\n\nNon"
    assert home["club_text"] == HOME_TEXTS["club_text"]


@pytest.mark.parametrize("blank", ["", "  ", None])
def test_blank_goes_back_to_the_default(db_session, blank):
    service = HomeContentService()
    service.update({"club_title": "Nous"})
    service.update({"club_title": blank})
    assert service.get()["club_title"] == HOME_TITLES["club_title"]


def test_defaults_sent_back_are_not_stored(db_session):
    """The form sends every field: the untouched ones keep following the code."""
    service = HomeContentService()
    service.update({**service.get(), "club_title": "Nous"})
    assert [row.key for row in db_session.query(AppSetting)] == ["site_home_club_title"]


def test_default_association_text_follows_the_donation_link(db_session):
    service = HomeContentService()
    service.update({**service.get(), "donation_url": f" {DONATION_URL} "})
    assert service.get_donation_url() == DONATION_URL
    assert service.get()["association_text"] == ASSOCIATION_TEXT_WITH_DONATION

    service.update({**service.get(), "donation_url": None})
    assert service.get_donation_url() is None
    assert service.get()["association_text"] == HOME_TEXTS["association_text"]


@pytest.mark.parametrize(
    "field, value",
    [
        ("hero_title", "x" * (HOME_TITLE_MAX + 1)),
        ("hero_text", "x" * (HOME_TEXT_MAX + 1)),
        ("donation_url", "http://www.helloasso.com/don"),
        ("donation_url", "javascript:alert(1)"),
        ("donation_url", "helloasso.com"),
        ("donation_url", "https://["),
        ("DISCORD_GUILD_ID", "1"),
    ],
)
def test_refused_values_store_nothing(db_session, purge, field, value):
    with pytest.raises(ValidationError) as error:
        HomeContentService().update({"club_title": "Nous", field: value})
    assert error.value.field == field
    assert db_session.query(AppSetting).count() == 0
    purge.assert_not_called()


def test_preview_shows_unsaved_values_and_stores_nothing(db_session, purge):
    service = HomeContentService()
    service.update({"club_title": "Nous", "hero_label": "Asso"})
    purge.reset_mock()

    token = service.create_preview({"club_title": "", "donation_url": DONATION_URL})

    preview = service.get_preview(token)
    assert preview["club_title"] == HOME_TITLES["club_title"]
    assert preview["hero_label"] == "Asso"
    assert preview["association_text"] == ASSOCIATION_TEXT_WITH_DONATION
    assert service.get()["club_title"] == "Nous"
    assert service.get_donation_url() is None
    purge.assert_not_called()


def test_preview_follows_the_same_rules(db_session):
    with pytest.raises(ValidationError):
        HomeContentService().create_preview({"donation_url": "http://x.fr"})


def test_unknown_preview(db_session):
    with pytest.raises(NotFoundError):
        HomeContentService().get_preview("unknown")


def test_defaults_fit_their_own_limits():
    assert all(len(text) <= HOME_TITLE_MAX for text in HOME_TITLES.values())
    assert len(set(HOME_FIELDS)) == len(HOME_FIELDS)
