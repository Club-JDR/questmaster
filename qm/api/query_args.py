"""Query-string readers shared by the list endpoints (the admin lists' filters)."""

from collections.abc import Collection
from datetime import datetime, timezone

from flask import request

from core.exceptions import ValidationError
from core.repositories.list_filters import Bounds

_TRUE = ("true", "1", "yes")
_FALSE = ("false", "0", "no")


def search_arg() -> str | None:
    """The ``search`` text, stripped, or None when empty."""
    return text_arg("search")


def text_arg(name: str) -> str | None:
    """A text parameter, stripped, or None when absent or empty.

    Args:
        name: Query parameter name.

    Returns:
        The text, or None.
    """
    return (request.args.get(name) or "").strip() or None


def utc_arg(name: str) -> datetime | None:
    """Parse an ISO 8601 query parameter as UTC (no offset = UTC, like the stored logs).

    Args:
        name: Query parameter name.

    Returns:
        The aware datetime, or None when absent.

    Raises:
        ValidationError: If the value is not an ISO 8601 datetime.
    """
    raw = (request.args.get(name) or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        raise ValidationError("Invalid datetime.", field=name) from None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def flag_arg(name: str) -> bool | None:
    """A ``true``/``false`` parameter.

    Args:
        name: Query parameter name.

    Returns:
        The boolean, or None when absent.

    Raises:
        ValidationError: If the value is neither true nor false.
    """
    raw = (request.args.get(name) or "").strip().lower()
    if not raw:
        return None
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    raise ValidationError("Expected true or false.", field=name)


def choices_arg(name: str, allowed: Collection[str]) -> tuple[str, ...]:
    """A repeatable parameter whose values must be known.

    Args:
        name: Query parameter name.
        allowed: The accepted values.

    Returns:
        The values given, in order (empty when absent).

    Raises:
        ValidationError: If a value is unknown.
    """
    values = tuple(value for value in request.args.getlist(name) if value)
    if any(value not in allowed for value in values):
        raise ValidationError(f"Unknown {name}.", field=name)
    return values


def bounds_arg(min_name: str, max_name: str) -> Bounds:
    """Two non-negative integer parameters as an inclusive range.

    Args:
        min_name: Lower bound's parameter name.
        max_name: Upper bound's parameter name.

    Returns:
        The range (a missing end is open).

    Raises:
        ValidationError: If a bound is not a non-negative integer.
    """

    def bound(name: str) -> int | None:
        raw = (request.args.get(name) or "").strip()
        if not raw:
            return None
        if not raw.isdigit():
            raise ValidationError("Expected a non-negative integer.", field=name)
        return int(raw)

    return Bounds(min=bound(min_name), max=bound(max_name))
