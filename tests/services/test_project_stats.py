"""Tests for ProjectStatsService: the projects' figures of a year, in all and by type."""

from datetime import date, datetime
from unittest.mock import patch

import pytest

from core.exceptions import ValidationError
from core.models import Project, ProjectKind, Todo
from core.services.project_stats import ProjectStatsService
from core.utils.timezone import APP_TIMEZONE

TODAY = date(2026, 12, 21)


def at(year: int, month: int, day: int, hour: int = 12) -> datetime:
    return datetime(year, month, day, hour, tzinfo=APP_TIMEZONE)


@pytest.fixture
def service(db_session):
    db_session.query(Project).delete()
    db_session.query(ProjectKind).delete()
    with patch("core.services.project_stats._today", return_value=TODAY):
        yield ProjectStatsService()


@pytest.fixture
def kinds(db_session, service):
    made = [ProjectKind(name="Événement"), ProjectKind(name="Outil")]
    db_session.add_all(made)
    db_session.flush()
    return made


def add(db_session, kind, created, **values) -> Project:
    project = Project(title="Projet", kind=kind, created_at=created, **values)
    db_session.add(project)
    db_session.flush()
    return project


def task(project, due_on, done_at=None) -> None:
    project.tasks.append(Todo(title="Tâche", due_on=due_on, done_at=done_at))


def test_counts_a_year_in_all_and_by_type(db_session, service, kinds):
    event, tool = kinds
    add(db_session, event, at(2025, 11, 1), status="done", ended_at=at(2026, 1, 10))  # 70 days
    add(db_session, event, at(2026, 2, 1), status="done", ended_at=at(2026, 2, 11))  # 10 days
    add(db_session, event, at(2026, 3, 1), status="done", ended_at=at(2026, 6, 9))  # 100 days
    add(db_session, tool, at(2026, 4, 1), status="dropped", ended_at=at(2026, 5, 1))
    add(db_session, tool, at(2026, 5, 1), status="active")
    add(db_session, tool, at(2025, 5, 1), status="active")  # another year
    db_session.flush()

    figures = service.statistics(2026)

    assert figures["year"] == 2026
    assert figures["years"] == [2026, 2025]
    assert figures["total"] == {
        "opened": 4,
        "finished": 3,
        "dropped": 1,
        "median_days": 70,
        "tasks_due": 0,
        "tasks_met": 0,
        "deadlines_due": 0,
        "deadlines_met": 0,
    }
    by_kind = {row["kind"]["name"]: row for row in figures["kinds"]}
    assert (by_kind["Événement"]["opened"], by_kind["Événement"]["finished"]) == (2, 3)
    assert by_kind["Outil"]["median_days"] is None
    assert (by_kind["Outil"]["opened"], by_kind["Outil"]["dropped"]) == (2, 1)


def test_counts_the_dated_tasks_met_by_their_day(db_session, service, kinds):
    project = add(db_session, kinds[0], at(2026, 1, 5), status="active")
    task(project, date(2026, 3, 1), at(2026, 3, 1, 22))  # met, its day in Paris
    task(project, date(2026, 3, 10), at(2026, 3, 12))  # late
    task(project, date(2026, 4, 1))  # missed
    task(project, date(2026, 12, 21))  # still today: not counted
    task(project, date(2026, 12, 30), at(2026, 12, 1))  # finished early: met
    task(project, date(2027, 1, 5), at(2026, 12, 1))  # next year
    db_session.flush()

    total = service.statistics(2026)["total"]

    assert (total["tasks_due"], total["tasks_met"]) == (4, 2)


def test_counts_the_projects_deadlines_met_by_their_end(db_session, service, kinds):
    event, tool = kinds
    created = at(2026, 1, 5)
    add(
        db_session,
        event,
        created,
        status="done",
        due_on=date(2026, 3, 1),
        ended_at=at(2026, 3, 1, 22),
    )
    add(
        db_session, event, created, status="done", due_on=date(2026, 3, 1), ended_at=at(2026, 3, 2)
    )
    add(db_session, tool, created, status="active", due_on=date(2026, 4, 1))  # missed
    add(
        db_session,
        tool,
        created,
        status="dropped",
        due_on=date(2026, 4, 1),
        ended_at=at(2026, 2, 1),
    )
    add(db_session, tool, created, status="active", due_on=date(2026, 12, 21))  # today: not yet
    add(
        db_session,
        tool,
        created,
        status="done",
        due_on=date(2026, 12, 30),
        ended_at=at(2026, 12, 1),
    )
    add(db_session, tool, created, status="active", due_on=date(2027, 1, 5))  # next year
    db_session.flush()

    figures = service.statistics(2026)

    assert (figures["total"]["deadlines_due"], figures["total"]["deadlines_met"]) == (4, 2)
    by_kind = {row["kind"]["name"]: row for row in figures["kinds"]}
    assert (by_kind["Événement"]["deadlines_due"], by_kind["Événement"]["deadlines_met"]) == (2, 1)
    assert (by_kind["Outil"]["deadlines_due"], by_kind["Outil"]["deadlines_met"]) == (2, 1)


def test_defaults_to_this_year_and_refuses_one_without_figures(service, kinds):
    assert service.statistics()["year"] == 2026
    assert service.statistics()["years"] == [2026]
    with pytest.raises(ValidationError):
        service.statistics(2024)
