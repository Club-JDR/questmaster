"""How the API names a person in another resource: their public profile, or nobody."""

from core.models import User


def person_json(user: User | None) -> dict | None:
    """A person named in an answer (who leads, who acted…).

    Args:
        user: The person, if any.

    Returns:
        Their public profile, or None.
    """
    return user.to_public_dict() if user else None
