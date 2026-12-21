"""The help centre on Discord: ``/aide <question>``, and « Réponse » in the FAQ channel.

Answered inline, in a message only the asker sees: both only read the articles. A question
without an answer is kept for the admins, without who asked it.
"""

import logging

from config.constants import HELP_SEARCH_MIN_LENGTH, QUICK_SEARCH_HELP
from core.exceptions import NotFoundError
from core.services.help import HelpService
from core.utils.discord_interaction import APPLICATION_COMMAND, MESSAGE_COMPONENT, private_answer
from core.utils.help_message import HELP_PREFIX, answer_embed, help_url, search_answer

logger = logging.getLogger(__name__)

#: Name of the slash command, registered by ``qm/cli.py``, and of its option.
HELP_COMMAND = "aide"
HELP_QUESTION_OPTION = "question"

# User-facing strings (French: the services' messages never reach Discord)
MSG_TOO_SHORT = "Posez votre question en quelques mots, par exemple `/aide inscription`."
MSG_NOTHING = (
    "Je n'ai pas trouvé de réponse à « {question} ». La question est transmise aux admins pour "
    "compléter l'aide. En attendant, cherchez autrement sur {url}, ou demandez à la communauté."
)
MSG_GONE = "Cette réponse n'existe plus : la FAQ va être mise à jour."


class HelpInteractionService:
    """Answer ``/aide`` and the FAQ channel's « Réponse »."""

    def __init__(self, help_service=None):
        self.help = help_service or HelpService()

    @staticmethod
    def handles(payload: dict) -> bool:
        """Whether an interaction is about the help centre.

        Args:
            payload: The interaction from Discord.

        Returns:
            True for one this service answers.
        """
        data = payload.get("data") or {}
        if payload.get("type") == APPLICATION_COMMAND:
            return data.get("name") == HELP_COMMAND
        custom_id = data.get("custom_id") or ""
        return payload.get("type") == MESSAGE_COMPONENT and custom_id.startswith(f"{HELP_PREFIX}:")

    def handle(self, payload: dict) -> dict:
        """Answer the command or the click.

        Args:
            payload: The (signature-checked) interaction from Discord.

        Returns:
            The interaction response: a message only its sender sees.
        """
        if payload.get("type") == APPLICATION_COMMAND:
            return self._ask(payload)
        return self._answer(payload["data"]["custom_id"])

    def _answer(self, custom_id: str) -> dict:
        """The detail behind a « Réponse » button."""
        raw = custom_id.split(":", 1)[1]
        try:
            article = self.help.get(int(raw))
        except NotFoundError, ValueError:
            return private_answer(MSG_GONE)
        if not article.published:
            return private_answer(MSG_GONE)
        return private_answer("", embeds=[answer_embed(article)])

    def _ask(self, payload: dict) -> dict:
        """The best articles for a question, or a word that none was found."""
        options = (payload.get("data") or {}).get("options") or []
        question = next(
            (str(o.get("value") or "") for o in options if o.get("name") == HELP_QUESTION_OPTION),
            "",
        ).strip()
        if len(question) < HELP_SEARCH_MIN_LENGTH:
            return private_answer(MSG_TOO_SHORT)
        hits = self.help.search(question, limit=1 + QUICK_SEARCH_HELP)
        if not hits:
            user = ((payload.get("member") or {}).get("user") or payload.get("user") or {}).get(
                "id"
            )
            self.help.record_unanswered(question, user_id=str(user) if user else None)
            return private_answer(MSG_NOTHING.format(question=question[:200], url=help_url()))
        answer = search_answer(question, [hit.article for hit in hits])
        return private_answer(answer["content"], embeds=answer["embeds"])
