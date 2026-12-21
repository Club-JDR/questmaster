"""The rules on Discord: « Détail » under an article of the rules channel.

Answered inline, in a message only the reader sees: it only reads the version in force.
"""

from config.constants import RULES_GENERAL
from core.services.rules import RulesService
from core.utils.discord_interaction import MESSAGE_COMPONENT, private_answer
from core.utils.rules_message import RULES_PREFIX, detail_embed, rules_url

# User-facing strings (French: the services' messages never reach Discord)
MSG_GONE = "Cet article n'est plus dans le règlement en vigueur. Le règlement complet : {url}"


class RulesInteractionService:
    """Answer the rules channel's « Détail »."""

    def __init__(self, rules_service=None):
        self.rules = rules_service or RulesService()

    @staticmethod
    def handles(payload: dict) -> bool:
        """Whether an interaction is a click on « Détail ».

        Args:
            payload: The interaction from Discord.

        Returns:
            True for one this service answers.
        """
        custom_id = (payload.get("data") or {}).get("custom_id") or ""
        return payload.get("type") == MESSAGE_COMPONENT and custom_id.startswith(
            f"{RULES_PREFIX}:"
        )

    def handle(self, payload: dict) -> dict:
        """Show the article in full, as the version in force has it.

        Args:
            payload: The (signature-checked) interaction from Discord.

        Returns:
            The interaction response: a message only its sender sees.
        """
        raw = payload["data"]["custom_id"].split(":", 1)[1]
        found = self.rules.published_article(int(raw)) if raw.isdigit() else None
        if found is None:
            return private_answer(MSG_GONE.format(url=rules_url(RULES_GENERAL)))
        return private_answer(
            "",
            embeds=[detail_embed(found.document, found.number, found.article)],
        )
