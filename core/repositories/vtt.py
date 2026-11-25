"""VTT repository for virtual tabletop data access."""

from core.models import Game, Vtt
from core.repositories.base import BaseRepository


class VttRepository(BaseRepository[Vtt]):
    """Repository for Vtt entities."""

    model_class = Vtt
    search_columns = [Vtt.id, Vtt.name]

    def base_query(self):
        """Return all VTTs ordered by name."""
        return self.session.query(Vtt).order_by(Vtt.name)

    def get_all_ordered(self) -> list[Vtt]:
        """Retrieve all VTTs ordered by name.

        Returns:
            List of Vtt instances sorted alphabetically.
        """
        return self.session.query(Vtt).order_by(Vtt.name).all()

    def get_by_name(self, name: str) -> Vtt | None:
        """Find a VTT by its name.

        Args:
            name: VTT name to search for.

        Returns:
            Vtt instance if found, None otherwise.
        """
        return self.session.query(Vtt).filter_by(name=name).first()

    def is_in_use(self, vtt_id: int) -> bool:
        """Whether any game (draft included) uses this VTT.

        Args:
            vtt_id: VTT ID.

        Returns:
            True if at least one game references the VTT.
        """
        return self.session.query(Game.id).filter(Game.vtt_id == vtt_id).first() is not None
