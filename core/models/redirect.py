"""Redirect model for permanent/temporary URL redirections of the public site."""

from datetime import datetime, timezone

from config.constants import REDIRECT_STATUS_CODES
from core.extensions import db
from core.models.base import SerializableMixin


class Redirect(db.Model, SerializableMixin):
    """An HTTP redirection from an old public-site path to a new URL.

    Created when migrating from WordPress (old permalinks) and automatically
    when a page/post slug changes, so existing links and search results keep
    working.

    Attributes:
        id: Primary key.
        source_path: Requested path to redirect, starting with ``/``.
        target_url: Destination (absolute URL or site-relative path).
        status_code: HTTP status, 301 (permanent) or 302 (temporary).
        hits: Number of times the redirection was served.
        last_hit_at: Last time the redirection was served.
        created_at: Creation timestamp.
    """

    __tablename__ = "redirect"

    _exclude_fields = []
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    source_path = db.Column(db.String(), nullable=False, unique=True)
    target_url = db.Column(db.String(), nullable=False)
    status_code = db.Column(db.SmallInteger, nullable=False, default=301, server_default="301")
    hits = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    last_hit_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        db.CheckConstraint(
            "status_code IN ({})".format(", ".join(str(c) for c in REDIRECT_STATUS_CODES)),
            name="ck_redirect_status_code",
        ),
    )

    @classmethod
    def from_dict(cls, data):
        return cls(
            id=data.get("id"),
            source_path=data.get("source_path"),
            target_url=data.get("target_url"),
            status_code=data.get("status_code", 301),
        )

    def __repr__(self):
        return f"<Redirect {self.source_path!r} -> {self.target_url!r} ({self.status_code})>"
