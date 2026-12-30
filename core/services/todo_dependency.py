"""The order of a project's tasks: a task may wait on others of its project (« Après… »).

A task waiting on one still open is blocked: it is neither posted in the admins' channel nor
recalled; once the last of them is done it is posted, if it is to be. A task never waits on
itself, on another project's, nor on one that waits on it, even through others. A dated task
is never due before an open dated task it waits on. Finishing a blocked task is the caller's
to confirm, like finishing one whose subtasks are left.

Helpers of ``TodoService``: no query of their own, no commit.
"""

from collections.abc import Iterable
from datetime import date

from core.exceptions import TodoStateError, ValidationError
from core.models import Todo


def _project_id(todo: Todo) -> int | None:
    """The project a task serves, before it is flushed too."""
    return todo.project.id if todo.project is not None else todo.project_id


def open_blockers(todo: Todo) -> list[Todo]:
    """The tasks a task still waits on.

    Args:
        todo: The task.

    Returns:
        Its blockers not done yet, the oldest first.
    """
    return [blocker for blocker in todo.blockers if blocker.done_at is None]


def is_blocked(todo: Todo) -> bool:
    """Whether a task still waits on another, open one.

    Args:
        todo: The task.

    Returns:
        True while one of its blockers is open.
    """
    return any(blocker.done_at is None for blocker in todo.blockers)


def _waits_on(todo: Todo, target: Todo) -> bool:
    """Whether a task waits on another, directly or through others."""
    seen: set[int] = set()
    pending = list(todo.blockers)
    while pending:
        blocker = pending.pop()
        if blocker is target:
            return True
        if blocker.id not in seen:
            seen.add(blocker.id)
            pending.extend(blocker.blockers)
    return False


def set_blockers(todo: Todo, blockers: Iterable[Todo]) -> bool:
    """Make a task wait on these tasks of its project, and on them only.

    Args:
        todo: The task, of a project.
        blockers: The tasks it is to wait on.

    Returns:
        Whether that changed what it waits on.

    Raises:
        ValidationError: ``TODO_BLOCKER_INVALID``: a task of no project, itself or another
            project's (``field`` ``after``); ``TODO_DEPENDENCY_CYCLE``: one of them waits on
            it (``details.title``).
    """
    wanted = sorted({blocker.id: blocker for blocker in blockers}.values(), key=lambda t: t.id)
    project_id = _project_id(todo)
    for blocker in wanted:
        if project_id is None or blocker is todo or blocker.project_id != project_id:
            raise ValidationError(
                "A task waits only on others of its project.",
                field="after",
                code="TODO_BLOCKER_INVALID",
            )
        if _waits_on(blocker, todo):
            raise ValidationError(
                "That task already waits on this one.",
                field="after",
                code="TODO_DEPENDENCY_CYCLE",
                details={"title": blocker.title},
            )
    if [blocker.id for blocker in wanted] == [blocker.id for blocker in todo.blockers]:
        return False
    todo.blockers = wanted
    return True


def check_day(todo: Todo, due_on: date | None) -> None:
    """Refuse a day before an open dated task this one waits on, or after one waiting on it.

    Args:
        todo: The task, open.
        due_on: Its day (None: no day, always fits).

    Raises:
        TodoStateError: ``TASK_BEFORE_BLOCKER`` or ``TASK_AFTER_DEPENDENT``, ``details``
            ``due_on`` and ``title`` of the task at odds.
    """
    if due_on is None:
        return
    for blocker in open_blockers(todo):
        if blocker.due_on is not None and due_on < blocker.due_on:
            raise _at_odds("TASK_BEFORE_BLOCKER", "before a task it waits on", blocker)
    for dependent in todo.dependents:
        open_dated = dependent.done_at is None and dependent.due_on is not None
        if open_dated and dependent.due_on < due_on:
            raise _at_odds("TASK_AFTER_DEPENDENT", "after a task waiting on it", dependent)


def _at_odds(code: str, words: str, other: Todo) -> TodoStateError:
    return TodoStateError(
        f"The task would be due {words}.",
        code=code,
        details={"due_on": other.due_on.isoformat(), "title": other.title},
    )


def released_by(todo: Todo) -> list[Todo]:
    """The open tasks a finished task leaves waiting on nothing.

    Args:
        todo: The task, just finished.

    Returns:
        Those of its dependents still open and no longer blocked.
    """
    return [
        dependent
        for dependent in todo.dependents
        if dependent.done_at is None and not is_blocked(dependent)
    ]
