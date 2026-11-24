"""AppSetting repository for configuration override data access."""

from sqlalchemy.dialects.postgresql import insert

from core.models import AppSetting
from core.repositories.base import BaseRepository
from core.utils.timezone import now_utc


class SettingRepository(BaseRepository[AppSetting]):
    """Repository for AppSetting (runtime config override) entities."""

    model_class = AppSetting

    def get_by_key(self, key: str) -> AppSetting | None:
        """Retrieve a setting override by its key.

        Args:
            key: Configuration key.

        Returns:
            AppSetting instance, or None if no override exists.
        """
        return self.session.get(AppSetting, key)

    def get_map(self) -> dict[str, str | None]:
        """Return all overrides as a ``{key: value}`` mapping.

        Returns:
            Dictionary mapping each stored key to its override value.
        """
        return {setting.key: setting.value for setting in self.get_all()}

    def upsert(self, key: str, value: str | None, updated_by_id: str | None = None) -> AppSetting:
        """Create or update a setting override.

        Args:
            key: Configuration key.
            value: Override value, or None.
            updated_by_id: Discord ID of the admin performing the change.

        Returns:
            The persisted AppSetting instance.
        """
        values = {"value": value, "updated_by_id": updated_by_id, "updated_at": now_utc()}
        # One statement: two admins saving a new setting at once both succeed.
        self.session.execute(
            insert(AppSetting)
            .values(key=key, **values)
            .on_conflict_do_update(index_elements=[AppSetting.key], set_=values)
        )
        return self.session.get(AppSetting, key, populate_existing=True)

    def delete_by_key(self, key: str) -> None:
        """Delete a setting override by key, if present.

        Args:
            key: Configuration key to remove.
        """
        setting = self.get_by_key(key)
        if setting is not None:
            self.session.delete(setting)
            self.session.flush()
