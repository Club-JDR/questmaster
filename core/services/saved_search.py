"""Saved searches of the games list: a member's named list queries."""

import logging
from uuid import uuid4

from config.constants import SAVED_SEARCH_NAME_MAX, SAVED_SEARCH_QUERY_MAX, SAVED_SEARCHES_MAX
from core.exceptions import NotFoundError, ValidationError
from core.extensions import db
from core.repositories.user import UserRepository
from core.utils.logger import sanitize_log_value

logger = logging.getLogger(__name__)


class SavedSearchService:
    """A member's saved searches, kept in order on the user (``User.saved_searches``).

    A saved search is ``{"id", "name", "query"}``: ``query`` is the games list's
    URL query string (``open=on&mine=gm``), stable when a system is renamed.
    """

    def __init__(self, repository: UserRepository | None = None):
        self.repo = repository or UserRepository()

    def _user(self, user_id: str):
        return self.repo.get_by_id_or_404(user_id)

    def list_for_user(self, user_id: str) -> list[dict]:
        """List a member's saved searches, oldest first.

        Args:
            user_id: Discord user ID.

        Returns:
            ``[{"id", "name", "query"}]``.

        Raises:
            NotFoundError: If the user does not exist.
        """
        return list(self._user(user_id).saved_searches or [])

    def create(self, user_id: str, name: str, query: str) -> dict:
        """Save a search under a name, after the others.

        Args:
            user_id: Discord user ID.
            name: What the member calls it (trimmed, 1 to ``SAVED_SEARCH_NAME_MAX`` characters).
            query: The list's URL query string (without ``?``; ``page`` dropped).

        Returns:
            The saved search.

        Raises:
            ValidationError: If the name or the query is empty or too long, or
                the member already has ``SAVED_SEARCHES_MAX`` of them.
            NotFoundError: If the user does not exist.
        """
        name, query = (name or "").strip(), (query or "").strip().lstrip("?")
        if not name or len(name) > SAVED_SEARCH_NAME_MAX:
            raise ValidationError(
                f"A name of 1 to {SAVED_SEARCH_NAME_MAX} characters is required.", field="name"
            )
        if len(query) > SAVED_SEARCH_QUERY_MAX:
            raise ValidationError(
                f"The query is longer than {SAVED_SEARCH_QUERY_MAX} characters.", field="query"
            )
        user = self._user(user_id)
        searches = list(user.saved_searches or [])
        if len(searches) >= SAVED_SEARCHES_MAX:
            raise ValidationError(
                f"At most {SAVED_SEARCHES_MAX} saved searches.", code="SAVED_SEARCHES_FULL"
            )
        saved = {"id": uuid4().hex[:12], "name": name, "query": query}
        user.saved_searches = [*searches, saved]
        db.session.commit()
        logger.info(f"User {sanitize_log_value(user_id)} saved a search")
        return saved

    def delete(self, user_id: str, search_id: str) -> None:
        """Delete one of a member's saved searches.

        Args:
            user_id: Discord user ID.
            search_id: The saved search's id.

        Raises:
            NotFoundError: If the user or the search (among theirs) does not exist.
        """
        user = self._user(user_id)
        searches = list(user.saved_searches or [])
        kept = [search for search in searches if search.get("id") != search_id]
        if len(kept) == len(searches):
            raise NotFoundError(
                "Saved search not found", resource_type="SavedSearch", resource_id=search_id
            )
        user.saved_searches = kept
        db.session.commit()
