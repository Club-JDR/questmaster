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
        name, query = self._clean_name(name), self._clean_query(query)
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

    def update(
        self, user_id: str, search_id: str, name: str | None = None, query: str | None = None
    ) -> dict:
        """Rename one of a member's saved searches, or change its filters.

        Args:
            user_id: Discord user ID.
            search_id: The saved search's id.
            name: The new name (as for :meth:`create`), or None to keep it.
            query: The new URL query string, or None to keep it.

        Returns:
            The saved search, updated.

        Raises:
            ValidationError: If the name or the query is empty or too long.
            NotFoundError: If the user or the search (among theirs) does not exist.
        """
        changes = {}
        if name is not None:
            changes["name"] = self._clean_name(name)
        if query is not None:
            changes["query"] = self._clean_query(query)
        user = self._user(user_id)
        searches = list(user.saved_searches or [])
        index = self._index_of(searches, search_id)
        searches[index] = {**searches[index], **changes}
        user.saved_searches = searches
        db.session.commit()
        logger.info(f"User {sanitize_log_value(user_id)} updated a saved search")
        return searches[index]

    def reorder(self, user_id: str, search_ids: list[str]) -> list[dict]:
        """Put a member's saved searches in a new order.

        Args:
            user_id: Discord user ID.
            search_ids: Every one of their searches' ids, each once, in the new order.

        Returns:
            The saved searches, in that order.

        Raises:
            ValidationError: If the ids are not exactly theirs.
            NotFoundError: If the user does not exist.
        """
        user = self._user(user_id)
        by_id = {search["id"]: search for search in user.saved_searches or []}
        if len(search_ids) != len(by_id) or set(search_ids) != set(by_id):
            raise ValidationError("Give every saved search's id, once each.", field="ids")
        user.saved_searches = [by_id[search_id] for search_id in search_ids]
        db.session.commit()
        logger.info(f"User {sanitize_log_value(user_id)} reordered their saved searches")
        return list(user.saved_searches)

    @staticmethod
    def _clean_name(name: str | None) -> str:
        """A name, trimmed, of 1 to ``SAVED_SEARCH_NAME_MAX`` characters."""
        name = (name or "").strip()
        if not name or len(name) > SAVED_SEARCH_NAME_MAX:
            raise ValidationError(
                f"A name of 1 to {SAVED_SEARCH_NAME_MAX} characters is required.", field="name"
            )
        return name

    @staticmethod
    def _clean_query(query: str | None) -> str:
        """A URL query string, without ``?``, of at most ``SAVED_SEARCH_QUERY_MAX`` characters."""
        query = (query or "").strip().lstrip("?")
        if len(query) > SAVED_SEARCH_QUERY_MAX:
            raise ValidationError(
                f"The query is longer than {SAVED_SEARCH_QUERY_MAX} characters.", field="query"
            )
        return query

    @staticmethod
    def _index_of(searches: list[dict], search_id: str) -> int:
        """Where a search is in the list (``NotFoundError`` when it is not)."""
        for index, search in enumerate(searches):
            if search.get("id") == search_id:
                return index
        raise NotFoundError(
            "Saved search not found", resource_type="SavedSearch", resource_id=search_id
        )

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
