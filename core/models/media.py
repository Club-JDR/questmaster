"""Media model for files uploaded to the admin media library."""

import uuid
from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import UUID

from config.constants import MEDIA_KIND_IMAGE, MEDIA_KINDS
from core.extensions import db
from core.models.base import SerializableMixin


class Media(db.Model, SerializableMixin):
    """A file (image or document) uploaded by an admin to the media library.

    Files are stored under a UUID-based ``path`` (relative to the media root);
    the uploader's original file name is kept for display only.

    Attributes:
        id: Primary key.
        uuid: Public, unguessable identifier used in file names and URLs.
        original_name: File name as uploaded (display only, never used on disk).
        path: Storage path relative to the media root (e.g. ``2026/11/<uuid>.webp``).
        mime: Detected MIME type of the stored file.
        kind: ``image`` or ``document``.
        size: Stored file size in bytes.
        width: Image width in pixels (images only).
        height: Image height in pixels (images only).
        alt_text: Text alternative for images (WCAG 1.1.1).
        is_decorative: Image is purely decorative (rendered with ``alt=""``).
        uploaded_by_id: Discord ID of the uploader (FK to ``user``).
        created_at: Upload timestamp.
        uploaded_by: The uploader.
    """

    __tablename__ = "media"

    _exclude_fields = []
    _relationship_fields = ["uploaded_by"]

    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(UUID(as_uuid=True), nullable=False, unique=True, default=uuid.uuid4)
    original_name = db.Column(db.String(), nullable=False)
    path = db.Column(db.String(), nullable=False, unique=True)
    mime = db.Column(db.String(), nullable=False)
    kind = db.Column(
        db.String(), nullable=False, default=MEDIA_KIND_IMAGE, server_default=MEDIA_KIND_IMAGE
    )
    size = db.Column(db.Integer, nullable=False)
    width = db.Column(db.Integer, nullable=True)
    height = db.Column(db.Integer, nullable=True)
    alt_text = db.Column(db.String(), nullable=True)
    is_decorative = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    uploaded_by_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    uploaded_by = db.relationship("User", foreign_keys=[uploaded_by_id])

    __table_args__ = (
        db.CheckConstraint(
            "kind IN ({})".format(", ".join(f"'{k}'" for k in MEDIA_KINDS)),
            name="ck_media_kind",
        ),
        db.Index("ix_media_created_at", "created_at"),
    )

    @classmethod
    def from_dict(cls, data):
        return cls(
            id=data.get("id"),
            original_name=data.get("original_name"),
            path=data.get("path"),
            mime=data.get("mime"),
            kind=data.get("kind", MEDIA_KIND_IMAGE),
            size=data.get("size"),
            width=data.get("width"),
            height=data.get("height"),
            alt_text=data.get("alt_text"),
            is_decorative=data.get("is_decorative", False),
            uploaded_by_id=data.get("uploaded_by_id"),
        )

    def __repr__(self):
        return f"<Media id={self.id} path={self.path!r} kind={self.kind}>"
