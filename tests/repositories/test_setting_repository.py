"""Tests for SettingRepository."""

from unittest.mock import patch

from core.repositories.setting import SettingRepository


def test_upsert_creates_then_updates(db_session):
    repo = SettingRepository()
    assert repo.upsert("test_upsert", "a", "1").value == "a"
    assert repo.upsert("test_upsert", "b", "2").value == "b"
    row = repo.get_by_key("test_upsert")
    assert (row.value, row.updated_by_id) == ("b", "2")


def test_upsert_of_a_row_another_request_just_created(db_session):
    """The row appears between this request's read and its write."""
    repo = SettingRepository()
    repo.upsert("test_upsert", "theirs")
    with patch.object(repo, "get_by_key", return_value=None):
        assert repo.upsert("test_upsert", "ours").value == "ours"
