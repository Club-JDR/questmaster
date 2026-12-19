"""An admin's message to several games at once, each in its own channel."""

import logging
from dataclasses import dataclass

from config.constants import DISCORD_MESSAGE_MAX_LENGTH, EVENT_ACTION_EDIT
from core.exceptions import ValidationError
from core.extensions import db
from core.repositories.game import GameRepository
from core.services.rate_limit import BROADCAST_LIMIT, RateLimitService
from core.utils.game_embeds import build_broadcast_content
from core.utils.logger import log_game_event

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BroadcastReport:
    """What became of a message sent to several games.

    Attributes:
        queued: Channels it is on its way to.
        skipped: Games left out: no channel, or neither open nor closed any more.
    """

    queued: int
    skipped: int


class GameBroadcastService:
    """Write to the channels of games picked by an admin, through the Discord outbox."""

    def __init__(self, repository=None, outbox=None):
        from core.services.discord_outbox import DiscordOutboxService

        self.repo = repository or GameRepository()
        self.outbox = outbox or DiscordOutboxService()
        self.rate_limits = RateLimitService()

    def send(
        self, game_ids: list[int], message: str, user_id: str, *, mention_players: bool = False
    ) -> BroadcastReport:
        """Queue a message for each game's channel, its GM mentioned.

        Args:
            game_ids: Games to write to.
            message: The text, the same for all.
            user_id: ID of the admin sending it.
            mention_players: Whether the players are mentioned too.

        Returns:
            The number of channels written to, and of games left out.

        Raises:
            ValidationError: If the message is empty, or too long for one of the games
                with its mentions (``MESSAGE_TOO_LONG``); nothing is then sent.
            RateLimitedError: If the admin sent too many of them.
        """
        cleaned = (message or "").strip()
        if not cleaned:
            raise ValidationError("A message is required.", field="message")
        wanted = set(game_ids)
        games = self.repo.find_live_with_channel(wanted)
        longest = max(
            (len(build_broadcast_content(game, cleaned, mention_players)) for game in games),
            default=0,
        )
        if longest > DISCORD_MESSAGE_MAX_LENGTH:
            raise ValidationError(
                "The message is too long once the mentions are added.",
                field="message",
                code="MESSAGE_TOO_LONG",
                details={
                    "overflow": longest - DISCORD_MESSAGE_MAX_LENGTH,
                    "limit": DISCORD_MESSAGE_MAX_LENGTH,
                },
            )
        self.rate_limits.hit(BROADCAST_LIMIT, user_id)
        for game in games:
            payload = {
                "game_id": game.id,
                "message": cleaned,
                "mention_players": mention_players,
            }
            self.outbox.enqueue("game_broadcast", payload, game_id=game.id)
            log_game_event(
                EVENT_ACTION_EDIT, game.id, "Message des admins dans le salon.", user_id=user_id
            )
        db.session.commit()
        logger.info(f"Message queued for {len(games)} game channel(s)")
        return BroadcastReport(queued=len(games), skipped=len(wanted) - len(games))
