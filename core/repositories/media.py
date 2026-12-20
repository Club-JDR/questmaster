"""Media repository for the admin media library."""

from pathlib import PurePosixPath

from sqlalchemy import func, or_

from config.constants import MEDIA_KIND_IMAGE
from core.models import Media, Page, Post, PostTemplate, System, Vtt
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

        A page, a post or a template counts once per way it uses it: as an image of its own, or in
        its text (the file or one of its resized variants, whatever the origin).

        Args:
            media_id: ID of the media.

        Returns:
            Number of pages, posts, articles' templates, systems and VTTs referencing it.
        """
        media = self.get_by_id(media_id)
        if media is None:
            return 0
        stem = str(PurePosixPath(media.path).with_suffix(""))
        counts = [
            self.session.query(func.count(Page.id)).filter(
                Page.body_md.contains(stem, autoescape=True)
            ),
            self.session.query(func.count(Post.id)).filter(
                Post.body_md.contains(stem, autoescape=True)
            ),
            self.session.query(func.count(Page.id)).filter(Page.og_image_media_id == media_id),
            self.session.query(func.count(Post.id)).filter(
                or_(Post.cover_media_id == media_id, Post.og_image_media_id == media_id)
            ),
            self.session.query(func.count(PostTemplate.id)).filter(
                or_(
                    PostTemplate.cover_media_id == media_id,
                    PostTemplate.og_image_media_id == media_id,
                    PostTemplate.body_md.contains(stem, autoescape=True),
                )
            ),
            self.session.query(func.count(System.id)).filter(System.icon_media_id == media_id),
            self.session.query(func.count(Vtt.id)).filter(Vtt.icon_media_id == media_id),
        ]
        return sum(query.scalar() for query in counts)
