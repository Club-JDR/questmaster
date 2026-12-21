"""The admins' projects' statistics, by calendar year and by type.

A project counts as opened the year it was created, and as finished or abandoned the year it
ended, which may be a later one. The median duration is that of the projects finished that
year, from their creation to their end. A milestone counts the year of its day, once that day
has passed or it was checked; it was met if checked by its day (in Paris).
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from statistics import median

from config.constants import PROJECT_DONE
from core.exceptions import ValidationError
from core.models import Project, ProjectMilestone
from core.repositories.project import ProjectKindRepository, ProjectRepository
from core.utils.timezone import APP_TIMEZONE, now_utc, to_local


@dataclass
class _Tally:
    """The figures of a year, for all projects or one type."""

    opened: int = 0
    finished: int = 0
    dropped: int = 0
    durations: list[int] = field(default_factory=list)
    milestones_due: int = 0
    milestones_met: int = 0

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

    def count_milestone(self, milestone: ProjectMilestone) -> None:
        """Count a milestone whose day passed, or that was checked."""
        self.milestones_due += 1
        if milestone.done_at and to_local(milestone.done_at).date() <= milestone.due_on:
            self.milestones_met += 1

    def as_dict(self) -> dict:
        """The figures, the median duration in whole days (None: nothing finished)."""
        return {
            "opened": self.opened,
            "finished": self.finished,
            "dropped": self.dropped,
            "median_days": round(median(self.durations)) if self.durations else None,
            "milestones_due": self.milestones_due,
            "milestones_met": self.milestones_met,
        }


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

    def statistics(self, year: int | None = None) -> dict:
        """The figures of a year.

        Args:
            year: The calendar year (in Paris; None: the current one).

        Returns:
            ``year``, the ``years`` there are, the ``total`` and the figures of each type
            (``kinds``, in the types' order), each with ``opened``, ``finished``, ``dropped``,
            ``median_days``, ``milestones_due`` and ``milestones_met``.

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
        passed = _today() - timedelta(days=1)
        for milestone, kind_id in self.repo.milestones_due(date(year, 1, 1), date(year, 12, 31)):
            if milestone.due_on > passed and milestone.done_at is None:
                continue
            for tally in (total, by_kind[kind_id]):
                tally.count_milestone(milestone)
        return {
            "year": year,
            "years": years,
            "total": total.as_dict(),
            "kinds": [
                {"kind": {"id": kind.id, "name": kind.name}, **by_kind[kind.id].as_dict()}
                for kind in self.kinds.get_all_ordered()
            ],
        }
