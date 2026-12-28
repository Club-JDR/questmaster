"""The admins' projects' statistics, by calendar year and by type.

A project counts as opened the year it was created, and as finished or abandoned the year it
ended, which may be a later one. The median duration is that of the projects finished that
year, from their creation to their end. A project's dated task (its steps, tasks of the todo)
counts the year of its deadline, once that day has passed or it was finished; it was met if
finished by its deadline (in Paris). A project's own deadline counts so too, met if the project
was finished by then; an abandoned project's does not count.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from statistics import median

from config.constants import PROJECT_DONE
from core.exceptions import ValidationError
from core.models import Project, Todo
from core.repositories.project import ProjectKindRepository, ProjectRepository
from core.utils.timezone import APP_TIMEZONE, now_utc, to_local


@dataclass
class _Tally:
    """The figures of a year, for all projects or one type."""

    opened: int = 0
    finished: int = 0
    dropped: int = 0
    durations: list[int] = field(default_factory=list)
    tasks_due: int = 0
    tasks_met: int = 0
    deadlines_due: int = 0
    deadlines_met: int = 0

    def count_project(self, project: Project, start: datetime, end: datetime) -> None:
        """Count a project opened or ended within the year."""
        if start <= project.created_at < end:
            self.opened += 1
        if project.ended_at is None or not start <= project.ended_at < end:
            return
        if project.status == PROJECT_DONE:
            self.finished += 1
            self.durations.append((project.ended_at - project.created_at).days)
        else:
            self.dropped += 1

    def count_task(self, todo: Todo) -> None:
        """Count a dated task whose deadline passed, or that was finished."""
        self.tasks_due += 1
        if todo.done_at and to_local(todo.done_at).date() <= todo.due_on:
            self.tasks_met += 1

    def count_deadline(self, project: Project) -> None:
        """Count a project's deadline that passed, or that it was finished for."""
        self.deadlines_due += 1
        if project.status == PROJECT_DONE and to_local(project.ended_at).date() <= project.due_on:
            self.deadlines_met += 1

    def as_dict(self) -> dict:
        """The figures, the median duration in whole days (None: nothing finished)."""
        return {
            "opened": self.opened,
            "finished": self.finished,
            "dropped": self.dropped,
            "median_days": round(median(self.durations)) if self.durations else None,
            "tasks_due": self.tasks_due,
            "tasks_met": self.tasks_met,
            "deadlines_due": self.deadlines_due,
            "deadlines_met": self.deadlines_met,
        }


def _is_pending(day: date, done: bool) -> bool:
    """Whether a deadline is yet to come and not met: not counted yet."""
    return day >= _today() and not done


def _today() -> date:
    """The current day in Paris."""
    return to_local(now_utc()).date()


class ProjectStatsService:
    """Count the admins' projects of a year, in all and by type (no ranking of the admins)."""

    def __init__(self, repository=None):
        self.repo = repository or ProjectRepository()
        self.kinds = ProjectKindRepository()

    def years(self) -> list[int]:
        """The years there are statistics for.

        Returns:
            From the current year back to that of the first project.
        """
        current = _today().year
        first = self.repo.first_opened()
        oldest = min(to_local(first).year, current) if first else current
        return list(range(current, oldest - 1, -1))

    def _count_days(self, year: int, total: _Tally, by_kind: dict[int, _Tally]) -> None:
        """Count the year's deadlines, of the projects' tasks and of the projects."""
        first, last = date(year, 1, 1), date(year, 12, 31)
        for todo, kind_id in self.repo.tasks_due(first, last):
            if not _is_pending(todo.due_on, todo.done_at is not None):
                for tally in (total, by_kind[kind_id]):
                    tally.count_task(todo)
        for project in self.repo.deadlines_due(first, last):
            if not _is_pending(project.due_on, project.status == PROJECT_DONE):
                for tally in (total, by_kind[project.kind_id]):
                    tally.count_deadline(project)

    def statistics(self, year: int | None = None) -> dict:
        """The figures of a year.

        Args:
            year: The calendar year (in Paris; None: the current one).

        Returns:
            ``year``, the ``years`` there are, the ``total`` and the figures of each type
            (``kinds``, in the types' order), each with ``opened``, ``finished``, ``dropped``,
            ``median_days``, ``tasks_due``, ``tasks_met``, ``deadlines_due`` and
            ``deadlines_met``.

        Raises:
            ValidationError: A year without statistics (``details.field`` ``year``).
        """
        years = self.years()
        year = years[0] if year is None else year
        if year not in years:
            raise ValidationError("No statistics for that year.", field="year")
        start = datetime(year, 1, 1, tzinfo=APP_TIMEZONE)
        end = datetime(year + 1, 1, 1, tzinfo=APP_TIMEZONE)
        total = _Tally()
        by_kind: dict[int, _Tally] = defaultdict(_Tally)
        for project in self.repo.of_period(start, end):
            for tally in (total, by_kind[project.kind_id]):
                tally.count_project(project, start, end)
        self._count_days(year, total, by_kind)
        return {
            "year": year,
            "years": years,
            "total": total.as_dict(),
            "kinds": [
                {"kind": {"id": kind.id, "name": kind.name}, **by_kind[kind.id].as_dict()}
                for kind in self.kinds.get_all_ordered()
            ],
        }
