"""Authorization checks shared by the API's endpoints.

Pure checks on an already-loaded game and user (with live roles from
``load_current_user()``): each endpoint module loads them through its own
service instance, so tests can patch that module's ``game_service``.
"""

from core.exceptions import UnauthorizedError
from core.models import Game, User


def ensure_game_editor(game: Game, user: User) -> None:
    """Ensure a user may manage a game: its GM or any admin (as the Jinja views).

    Args:
        game: The game.
        user: The authenticated user, with live roles.

    Raises:
        UnauthorizedError: If the user is neither the GM nor an admin.
    """
    if game.gm_id != user.id and not user.is_admin:
        raise UnauthorizedError(
            "Only the game's GM or an admin can modify this game.",
            action="modify_game",
        )


def ensure_gm(user: User) -> None:
    """Ensure a user holds the GM role.

    Args:
        user: The authenticated user, with live roles.

    Raises:
        UnauthorizedError: If the user is not a GM.
    """
    if not user.is_gm:
        raise UnauthorizedError("GM role required.", action="require_gm")
