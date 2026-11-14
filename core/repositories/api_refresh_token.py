"""ApiRefreshToken repository: data access for the API's refresh tokens."""

from datetime import datetime

from sqlalchemy import or_

from core.models import ApiRefreshToken
from core.repositories.base import BaseRepository


class ApiRefreshTokenRepository(BaseRepository[ApiRefreshToken]):
    """Repository for ApiRefreshToken entities (queries only, never commits)."""

    model_class = ApiRefreshToken

    def get_by_hash_for_update(self, token_hash: str) -> ApiRefreshToken | None:
        """Lock and return the token row with this hash.

        The row lock serialises concurrent uses of the same token, so exactly one
        of two simultaneous refreshes rotates it and the other sees it used.

        Args:
            token_hash: Hex SHA-256 of the raw token.

        Returns:
            The locked row, or None if no token has this hash.
        """
        return (
            self.session.query(ApiRefreshToken)
            .filter(ApiRefreshToken.token_hash == token_hash)
            .with_for_update()
            .one_or_none()
        )

    def revoke_family(self, family_id: str, now: datetime) -> int:
        """Mark every not-yet-revoked token of a login session revoked.

        Args:
            family_id: The login session.
            now: Revocation time.

        Returns:
            Number of rows updated.
        """
        return (
            self.session.query(ApiRefreshToken)
            .filter(ApiRefreshToken.family_id == family_id, ApiRefreshToken.revoked_at.is_(None))
            .update({ApiRefreshToken.revoked_at: now}, synchronize_session=False)
        )

    def revoke_for_user(self, user_id: str, now: datetime) -> int:
        """Mark every not-yet-revoked token of a user revoked (all their sessions).

        Args:
            user_id: The user.
            now: Revocation time.

        Returns:
            Number of rows updated.
        """
        return (
            self.session.query(ApiRefreshToken)
            .filter(ApiRefreshToken.user_id == user_id, ApiRefreshToken.revoked_at.is_(None))
            .update({ApiRefreshToken.revoked_at: now}, synchronize_session=False)
        )

    def delete_stale(self, before: datetime) -> int:
        """Delete tokens that expired or were revoked before the given time.

        Used tokens are kept until they expire: a replay of one must still be
        recognised as a reuse (and revoke its family) while it would be valid.

        Args:
            before: Cut-off time.

        Returns:
            Number of deleted rows.
        """
        return (
            self.session.query(ApiRefreshToken)
            .filter(or_(ApiRefreshToken.expires_at < before, ApiRefreshToken.revoked_at < before))
            .delete(synchronize_session=False)
        )
