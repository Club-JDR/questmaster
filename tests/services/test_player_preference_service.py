"""Tests for PlayerPreferenceService: what a member likes to play."""

import pytest

from config.constants import SYSTEM_INTEREST_ROLE_GM, SYSTEM_INTEREST_ROLE_PLAYER
from core.exceptions import ValidationError
from core.models import UserSystemInterest
from core.services.player_preferences import PlayerPreferenceService
from tests.factories import SystemFactory, UserFactory, VttFactory


@pytest.fixture
def member(db_session):
    """A member without preferences."""
    return UserFactory(db_session)


def interests(db_session, user_id: str) -> dict[tuple[int, str], str | None]:
    rows = db_session.query(UserSystemInterest).filter_by(user_id=user_id).all()
    return {(row.system_id, row.role): row.note for row in rows}


class TestPlayerPreferenceService:
    def test_starts_empty(self, member):
        assert PlayerPreferenceService().get(member.id) == {
            "system_ids": [],
            "ambiences": [],
            "vtt_ids": [],
            "availability": [],
        }

    def test_saves_cleaned_and_reads_back(self, member, db_session):
        system, vtt = SystemFactory(db_session), VttFactory(db_session)
        service = PlayerPreferenceService()

        saved = service.update(
            member.id,
            {
                "system_ids": [system.id, system.id],
                "ambiences": ["epic", "chill"],
                "vtt_ids": [vtt.id],
                "availability": [
                    {"weekday": 6, "start": "20:30", "end": "01:00"},
                    {"weekday": 2, "start": "20:00:00", "end": "23:30"},
                    {"weekday": 6, "start": "14:00", "end": "18:00"},
                    {"weekday": 2, "start": "20:00", "end": "23:30"},
                ],
            },
        )

        assert saved == {
            "system_ids": [system.id],
            "ambiences": ["chill", "epic"],
            "vtt_ids": [vtt.id],
            "availability": [
                {"weekday": 2, "start": "20:00", "end": "23:30"},
                {"weekday": 6, "start": "14:00", "end": "18:00"},
                {"weekday": 6, "start": "20:30", "end": "01:00"},
            ],
        }
        assert service.get(member.id) == saved

    def test_systems_are_the_player_interests(self, member, db_session):
        """Kept interests keep their note, dropped ones go, GM interests stay."""
        kept, dropped, added = (SystemFactory(db_session) for _ in range(3))
        for system, role, note in (
            (kept, SYSTEM_INTEREST_ROLE_PLAYER, "le mardi"),
            (dropped, SYSTEM_INTEREST_ROLE_PLAYER, None),
            (dropped, SYSTEM_INTEREST_ROLE_GM, None),
        ):
            db_session.add(
                UserSystemInterest(user_id=member.id, system_id=system.id, role=role, note=note)
            )
        db_session.flush()

        PlayerPreferenceService().update(member.id, {"system_ids": [kept.id, added.id]})

        assert interests(db_session, member.id) == {
            (kept.id, SYSTEM_INTEREST_ROLE_PLAYER): "le mardi",
            (added.id, SYSTEM_INTEREST_ROLE_PLAYER): None,
            (dropped.id, SYSTEM_INTEREST_ROLE_GM): None,
        }

    def test_a_key_left_out_is_emptied(self, member, db_session):
        service = PlayerPreferenceService()
        service.update(
            member.id, {"ambiences": ["comic"], "system_ids": [SystemFactory(db_session).id]}
        )

        assert service.update(member.id, {}) == service.get(member.id)
        assert service.get(member.id)["ambiences"] == []
        assert service.get(member.id)["system_ids"] == []

    @pytest.mark.parametrize(
        ("data", "field"),
        [
            ({"system_ids": [999_999_999]}, "system_ids"),
            ({"vtt_ids": [999_999_999]}, "vtt_ids"),
            ({"ambiences": ["gloomy"]}, "ambiences"),
            ({"availability": [{"weekday": 0, "start": "20:00", "end": "23:00"}]}, "availability"),
            ({"availability": [{"weekday": 8, "start": "20:00", "end": "23:00"}]}, "availability"),
            ({"availability": [{"weekday": 1, "start": "25:00", "end": "23:00"}]}, "availability"),
            ({"availability": [{"weekday": 1, "start": "soir", "end": "23:00"}]}, "availability"),
            ({"availability": [{"weekday": 1, "start": "20:00", "end": "20:00"}]}, "availability"),
            (
                {
                    "availability": [
                        {"weekday": 1, "start": "10:00", "end": "12:00"},
                        {"weekday": 1, "start": "14:00", "end": "18:00"},
                        {"weekday": 1, "start": "20:00", "end": "23:00"},
                    ]
                },
                "availability",
            ),
        ],
    )
    def test_refuses_unknown_values(self, member, data, field):
        with pytest.raises(ValidationError) as error:
            PlayerPreferenceService().update(member.id, data)
        assert error.value.field == field

    def test_one_unknown_id_among_known_ones_is_refused(self, member, db_session):
        known = [SystemFactory(db_session).id for _ in range(3)]
        with pytest.raises(ValidationError) as error:
            PlayerPreferenceService().update(member.id, {"system_ids": [*known, 999_999_999]})
        assert error.value.field == "system_ids"

    def test_ids_are_checked_in_one_query_whatever_their_number(
        self, member, db_session, count_queries
    ):
        ids = [SystemFactory(db_session).id for _ in range(5)]
        with count_queries() as statements:
            PlayerPreferenceService()._known_ids(ids, PlayerPreferenceService().systems, "s")
        assert len(statements) == 1


class TestFitFilter:
    def test_keeps_the_criteria_asked_and_set(self, member, db_session):
        system = SystemFactory(db_session)
        service = PlayerPreferenceService()
        service.update(member.id, {"system_ids": [system.id], "ambiences": ["chill"]})

        fit = service.fit_filter(member.id, ["systems", "vtts"])

        # vtts asked but empty: no filter; ambiences set but not asked.
        assert fit == {"user_id": member.id, "system_ids": [system.id]}

    def test_availability_counts_even_empty(self, member):
        """Without windows, the member's own sessions still rule games out."""
        fit = PlayerPreferenceService().fit_filter(member.id, ["availability"])
        assert fit == {"user_id": member.id, "availability": []}


class TestWindowEnds:
    def test_an_end_left_out_is_midnight(self, member):
        saved = PlayerPreferenceService().update(
            member.id,
            {
                "availability": [
                    {"weekday": 6, "start": "20:00", "end": None},
                    {"weekday": 5, "start": "14:00", "end": ""},
                    {"weekday": 7, "start": "14:00"},
                ]
            },
        )
        assert saved["availability"] == [
            {"weekday": 5, "start": "14:00", "end": "00:00"},
            {"weekday": 6, "start": "20:00", "end": "00:00"},
            {"weekday": 7, "start": "14:00", "end": "00:00"},
        ]

    def test_a_malformed_end_is_still_refused(self, member):
        with pytest.raises(ValidationError):
            PlayerPreferenceService().update(
                member.id, {"availability": [{"weekday": 6, "start": "20:00", "end": "tard"}]}
            )


class TestWindowOverlaps:
    @pytest.mark.parametrize(
        ("first", "second"),
        [
            (("14:00", "18:00"), ("17:00", "23:00")),
            (("20:00", "02:00"), ("23:00", "00:00")),
            (("14:00", "00:00"), ("20:00", "23:00")),
        ],
    )
    def test_refuses_overlapping_windows(self, member, first, second):
        windows = [{"weekday": 6, "start": start, "end": end} for start, end in (first, second)]
        with pytest.raises(ValidationError) as error:
            PlayerPreferenceService().update(member.id, {"availability": windows})
        assert error.value.code == "AVAILABILITY_OVERLAP"

    def test_back_to_back_windows_are_fine(self, member):
        windows = [
            {"weekday": 6, "start": "14:00", "end": "18:00"},
            {"weekday": 6, "start": "18:00", "end": "00:00"},
            {"weekday": 7, "start": "14:00", "end": "18:00"},
        ]
        saved = PlayerPreferenceService().update(member.id, {"availability": windows})
        assert len(saved["availability"]) == 3
