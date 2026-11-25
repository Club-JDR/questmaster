"""VTT service for virtual tabletop business logic."""

import logging

from core.exceptions import NotFoundError, ResourceInUseError, ValidationError
from core.extensions import cache, db
from core.models import Vtt
from core.repositories.base import Pagination
from core.repositories.vtt import VttRepository
from core.services.media import MediaService
from core.utils.logger import sanitize_log_value

logger = logging.getLogger(__name__)

_LIST_CACHE_KEY = "vtts:list"


class VttService:
    """Service layer for Vtt (virtual tabletop) operations.

    Handles CRUD operations with cache invalidation.
    """

    def __init__(self, repository=None, media_service=None):
        self.repo = repository or VttRepository()
        self.media = media_service or MediaService()

    def get_all(self) -> list[Vtt]:
        """Get all VTTs ordered by name.

        Returns:
            List of Vtt instances.
        """
        return self.repo.get_all_ordered()

    def get_all_data(self) -> list[dict]:
        """Get all vtts, serialised.

        Cached as plain dicts, never ORM objects: a deployment that adds a column
        must not read rows pickled before it.

        Returns:
            The vtts' dicts, ordered by name.
        """
        data = cache.get(_LIST_CACHE_KEY)
        if data is None:
            data = [vtt.to_dict() for vtt in self.get_all()]
            cache.set(_LIST_CACHE_KEY, data)
        return data

    @staticmethod
    def clear_cache() -> None:
        """Drop the cached vtts list, on every mutation and ``flask clear-cache vtts``."""
        cache.delete(_LIST_CACHE_KEY)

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
        self.media.apply_icon_choice(icon_data)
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
            ValidationError: If the new name is taken or the icon media is not an image.
        """
        vtt = self.repo.get_by_id_or_404(id)
        if "name" in data and data["name"] != vtt.name and self.repo.get_by_name(data["name"]):
            raise ValidationError("Vtt name already exists.", field="name")
        self.media.apply_icon_choice(data)
        vtt.update_from_dict(data)
        db.session.commit()
        self.clear_cache()
        logger.info(f"VTT {id} updated")
        return vtt

    def delete(self, id: int) -> None:
        """Delete a VTT.

        Args:
            id: VTT ID.

        Raises:
            ResourceInUseError: If a game (draft included) still uses the VTT.
        """
        vtt = self.repo.get_by_id_or_404(id)
        if self.repo.is_in_use(id):
            raise ResourceInUseError("VTT is used by games.", resource_type="Vtt", resource_id=id)
        self.repo.delete(vtt)
        db.session.commit()
        self.clear_cache()
        logger.info(f"VTT {id} deleted")
