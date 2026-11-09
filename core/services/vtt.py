"""VTT service for virtual tabletop business logic."""

import logging

from core.exceptions import NotFoundError, ValidationError
from core.extensions import cache, db
from core.models import Vtt
from core.repositories.base import Pagination
from core.repositories.vtt import VttRepository
from core.services.media import MediaService
from core.utils.logger import sanitize_log_value

logger = logging.getLogger(__name__)


class VttService:
    """Service layer for Vtt (virtual tabletop) operations.

    Handles CRUD operations with cache invalidation.
    """

    def __init__(self, repository=None):
        self.repo = repository or VttRepository()

    @cache.memoize()
    def get_all(self) -> list[Vtt]:
        """Get all VTTs ordered by name.

        Returns:
            List of Vtt instances.
        """
        return self.repo.get_all_ordered()

    @staticmethod
    def _resolve_icon_media(data: dict) -> None:
        """Turn an ``icon_media_id`` choice into the stored icon URL (in place).

        When an image of the media library is picked, ``icon`` is set to its
        public URL so templates and Discord embeds keep reading ``icon``.

        Args:
            data: Field values, possibly holding ``icon_media_id``.
        """
        if "icon_media_id" not in data:
            return
        media_id, url = MediaService().resolve_image(data["icon_media_id"])
        data["icon_media_id"] = media_id
        if url:
            data["icon"] = url

    @classmethod
    def clear_cache(cls) -> None:
        """Drop the cached VTT list.

        Uses the class (not a specific instance) so this busts the cache for
        every ``VttService`` instance across the app, not just the one that
        happens to call it — several modules keep their own module-level
        instance. Called on every mutation, and by ``flask clear-cache vtts``
        for out-of-band fixes.
        """
        cache.delete_memoized(cls.get_all)

    def list_paginated(
        self, page: int = 1, per_page: int = 25, search: str | None = None
    ) -> Pagination:
        """Get a paginated, optionally searched, list of VTTs.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            search: Optional term matched against VTT ID and name.

        Returns:
            Pagination result of Vtt instances.
        """
        return self.repo.paginate(page=page, per_page=per_page, search=search)

    def get_by_id(self, id: int) -> Vtt:
        """Get VTT by ID.

        Args:
            id: VTT ID.

        Returns:
            Vtt instance.

        Raises:
            NotFoundError: If VTT does not exist.
        """
        vtt = self.repo.get_by_id(id)
        if not vtt:
            raise NotFoundError(
                f"Vtt with id {id} not found",
                resource_type="Vtt",
                resource_id=id,
            )
        return vtt

    def create(self, name: str, icon: str = None, icon_media_id: int | None = None) -> Vtt:
        """Create a new VTT.

        Args:
            name: VTT name (must be unique).
            icon: Optional icon path.
            icon_media_id: Optional icon picked from the media library
                (overrides ``icon`` with its public URL).

        Returns:
            Created Vtt instance.

        Raises:
            ValidationError: If name already exists or the icon media is not an image.
        """
        if self.repo.get_by_name(name):
            raise ValidationError("Vtt name already exists.", field="name")
        icon_data = {"icon": icon, "icon_media_id": icon_media_id}
        self._resolve_icon_media(icon_data)
        vtt = Vtt(name=name, **icon_data)
        self.repo.add(vtt)
        db.session.commit()
        self.clear_cache()
        logger.info(f"VTT {vtt.id} created: {sanitize_log_value(name)}")
        return vtt

    def update(self, id: int, data: dict) -> Vtt:
        """Update an existing VTT.

        Args:
            id: VTT ID.
            data: Dictionary of fields to update.

        Returns:
            Updated Vtt instance.

        Raises:
            ValidationError: If the icon media is not an image.
        """
        vtt = self.repo.get_by_id_or_404(id)
        self._resolve_icon_media(data)
        vtt.update_from_dict(data)
        db.session.commit()
        self.clear_cache()
        logger.info(f"VTT {id} updated")
        return vtt

    def delete(self, id: int) -> None:
        """Delete a VTT.

        Args:
            id: VTT ID.
        """
        vtt = self.repo.get_by_id_or_404(id)
        self.repo.delete(vtt)
        db.session.commit()
        self.clear_cache()
        logger.info(f"VTT {id} deleted")
