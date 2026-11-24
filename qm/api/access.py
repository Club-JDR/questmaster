"""Authorization checks shared by the API's endpoints.

Pure checks on an already-loaded game and user (with live roles from
``load_current_user()``): each endpoint module loads them through its own
service instance, so tests can patch that module's ``game_service``.
"""

from core.exceptions import NotFoundError, UnauthorizedError
from core.models import Game, User


def ensure_game_editor(game: Game, user: User) -> None:
    """Ensure a user may manage a game: its GM or any admin.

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


def can_manage_game(game: Game, user: User | None) -> bool:
    """Whether a user may manage a game: its GM or any admin.

    Args:
        game: The game.
        user: The authenticated user with live roles, or None (anonymous).

    Returns:
        True for the game's GM and for admins.
    """
    return user is not None and (game.gm_id == user.id or user.is_admin)


def ensure_game_visible(game: Game, user: User | None) -> None:
    """Ensure a user may see a game: a draft is its GM's and the admins'.

    Args:
        game: The game.
        user: The authenticated user with live roles, or None (anonymous).

    Raises:
        NotFoundError: For someone else's draft, as if it did not exist.
    """
    if game.status == "draft" and not can_manage_game(game, user):
        raise NotFoundError("Game not found", resource_type="Game", resource_id=game.slug)


def is_game_participant(game: Game, user: User | None) -> bool:
    """Whether a user takes part in a game: its GM, an admin or a registered player.

    The people who see the game's Discord channel link and may report a problem.

    Args:
        game: The game.
        user: The authenticated user with live roles, or None (anonymous).

    Returns:
        True for the GM, admins and the game's players.
    """
    if user is None:
        return False
    return can_manage_game(game, user) or any(player.id == user.id for player in game.players)


def ensure_game_participant(game: Game, user: User) -> None:
    """Ensure a user takes part in a game (GM, admin or registered player).

    Args:
        game: The game.
        user: The authenticated user, with live roles.

    Raises:
        UnauthorizedError: If the user is neither the GM, an admin nor a player.
    """
    if not is_game_participant(game, user):
        raise UnauthorizedError(
            "Only the game's GM, an admin or one of its players can do this.",
            action="game_participant",
        )
