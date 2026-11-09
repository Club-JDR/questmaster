"""Media repository for the admin media library."""

from sqlalchemy import func, or_

from config.constants import MEDIA_KIND_IMAGE
from core.models import Media, Page, Post, System, Vtt
from core.repositories.base import BaseRepository


class MediaRepository(BaseRepository[Media]):
    """Repository for Media entities."""

    model_class = Media
    search_columns = [Media.original_name, Media.alt_text]

    def base_query(self):
        """Return all media, most recent first."""
        return self.session.query(Media).order_by(Media.created_at.desc(), Media.id.desc())

    def list_images(self) -> list[Media]:
        """List every image of the library, most recent first.

        Returns:
            Image media, most recent first.
        """
        return self.base_query().filter(Media.kind == MEDIA_KIND_IMAGE).all()

    def count_references(self, media_id: int) -> int:
        """Count the contents and settings that use a media.

        Args:
            media_id: ID of the media.

        Returns:
            Number of pages, posts, systems and VTTs referencing it.
        """
        counts = [
            self.session.query(func.count(Page.id)).filter(Page.og_image_media_id == media_id),
            self.session.query(func.count(Post.id)).filter(
                or_(Post.cover_media_id == media_id, Post.og_image_media_id == media_id)
            ),
            self.session.query(func.count(System.id)).filter(System.icon_media_id == media_id),
            self.session.query(func.count(Vtt.id)).filter(Vtt.icon_media_id == media_id),
        ]
        return sum(query.scalar() for query in counts)
