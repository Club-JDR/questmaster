"""ApiRefreshToken model: a browser session's rotating API refresh token."""

from datetime import datetime, timezone

from core.extensions import db
from core.models.base import SerializableMixin


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ApiRefreshToken(db.Model, SerializableMixin):
    """One refresh token of the API's cookie-based browser sessions.

    The raw token (an opaque random value) only ever lives in the user's
    ``HttpOnly`` cookie; the table keeps its SHA-256 hash. Each use rotates it:
    the row is marked ``used_at`` and a new row of the same ``family_id`` (the
    login session) is issued. Presenting an already-used token again means it
    leaked and revokes the whole family, except just after its rotation (see
    ``ApiAuthService.rotate``).

    Attributes:
        id: Primary key.
        user_id: Owner (deleted with the user).
        family_id: Login session the token belongs to (one per Discord login).
        token_hash: Hex SHA-256 of the raw token.
        created_at: Issue time.
        expires_at: The token is refused after this time.
        used_at: When it was rotated (single use), None while current.
        revoked_at: When its family was revoked (logout, reuse, lost player role).
        impersonator_id: The admin who opened the session as ``user_id`` (view-as),
            None for the user's own session; kept by rotations.
    """

    __tablename__ = "api_refresh_token"

    _exclude_fields = ["token_hash"]
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True
    )
    family_id = db.Column(db.String(32), nullable=False, index=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utcnow, server_default=db.func.now()
    )
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    used_at = db.Column(db.DateTime(timezone=True), nullable=True)
    revoked_at = db.Column(db.DateTime(timezone=True), nullable=True)
    impersonator_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="CASCADE"), nullable=True
    )

    def __repr__(self) -> str:
        return f"<ApiRefreshToken {self.id} user={self.user_id} family={self.family_id}>"
