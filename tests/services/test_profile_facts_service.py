"""Tests of what members say of themselves: gender and experience."""

import pytest

from core.exceptions import NotFoundError, ValidationError
from core.models import User
from core.services.profile_facts import ProfileFacts, ProfileFactsService
from core.utils.timezone import now_utc
from tests.factories import UserFactory


@pytest.fixture
def service(db_session):
    return ProfileFactsService()


@pytest.fixture
def ada(db_session):
    return UserFactory(db_session, name="Ada")


def test_nothing_given_at_first(service, ada):
    assert service.get(ada.id) == ProfileFacts()


def test_each_is_shown_apart(service, ada):
    mine = ProfileFacts(gender="woman", experience=4, experience_shown=True)
    assert service.update(ada.id, mine) == mine

    assert service.seen_by(ada, ada.id) == mine
    assert service.seen_by(ada, "1") == ProfileFacts(experience=4, experience_shown=True)


def test_one_removed_is_no_longer_shown(service, ada):
    service.update(ada.id, ProfileFacts("man", True, 2, True))
    assert service.update(ada.id, ProfileFacts(None, True, None, True)) == ProfileFacts()


@pytest.mark.parametrize(
    ("facts", "field"),
    [
        (ProfileFacts(gender="Femme"), "gender"),
        (ProfileFacts(experience=0), "experience"),
        (ProfileFacts(experience=6), "experience"),
    ],
)
def test_an_unknown_answer_is_refused(service, ada, facts, field):
    with pytest.raises(ValidationError) as refusal:
        service.update(ada.id, facts)
    assert refusal.value.field == field


def test_an_unknown_member(service):
    with pytest.raises(NotFoundError):
        service.get("999999999999999999")


def test_never_in_the_user_s_own_json(service, ada):
    service.update(ada.id, ProfileFacts("non_binary", True, 5, True))
    for data in (ada.to_dict(), ada.to_public_dict()):
        assert not {"gender", "gender_shown", "experience", "experience_shown"} & set(data)


def test_club_counts_leave_the_rare_answers_out(db_session, service):
    db_session.query(User).update({"gender": None, "experience": None}, synchronize_session=False)
    for count, gender, level in ((5, "woman", 3), (4, "other", 1)):
        for _ in range(count):
            user = UserFactory(db_session)
            user.gender, user.experience = gender, level
    UserFactory(db_session, not_player_as_of=now_utc()).gender = "other"
    db_session.flush()

    assert service.club_counts() == {
        "genders": [{"key": "woman", "label": "Femme", "n": 5}],
        "experiences": [{"key": "3", "label": "Habitué·e", "n": 5}],
    }


def test_a_roster_gets_only_the_experience_shown(service, db_session, ada):
    bob = UserFactory(db_session, name="Bob")
    eve = UserFactory(db_session, name="Eve")
    service.update(ada.id, ProfileFacts(experience=5, experience_shown=True))
    service.update(bob.id, ProfileFacts(experience=2, experience_shown=False))

    assert service.shown_experiences([ada, bob, eve]) == {ada.id: 5}
