"""The rules on Discord: « Détail » under an article of the rules channel, « J'accepte » under
each document, and the articles offered while ``/avertir``'s ``article`` is typed: each article,
then each breach of its sanctions table (``<article id>:<breach id>``), with the sanction the table
plans once the member is chosen. That sanction tells the member's past infractions, so it is only
shown to an admin (by the roles Discord signs with the interaction): anyone may type the command.

Answered inline, in a message only the reader sees. « J'accepte » records the acceptance of the
version in force, its reader's account made on the spot if they have none (a newcomer, before
being welcomed), without waiting on Discord for their profile.
"""

from config.constants import (
    DISCORD_AUTOCOMPLETE_MAX,
    DISCORD_NAME_MAX,
    RULES_DOCUMENTS,
    RULES_GENERAL,
    RULES_NAMES,
    USER_PLACEHOLDER_NAME,
)
from core.exceptions import NotFoundError
from core.models import Infraction
from core.services.interaction_actor import is_admin_interaction
from core.services.moderation import ModerationService, plan_sanction
from core.services.rules import PublishedArticle, RulesService
from core.services.user import UserService
from core.utils.discord_components import clip
from core.utils.discord_interaction import (
    AUTOCOMPLETE,
    MESSAGE_COMPONENT,
    choices_answer,
    focused_option,
    private_answer,
)
from core.utils.rules_message import (
    RULES_ACCEPT_PREFIX,
    RULES_PREFIX,
    article_label,
    article_name,
    detail_embed,
    rules_url,
    sanction_name,
    time_name,
)
from core.utils.todo_detection import normalize

# User-facing strings (French: the services' messages never reach Discord)
MSG_GONE = "Cet article n'est plus dans le règlement en vigueur. Le règlement complet : {url}"
MSG_ACCEPTED = "C'est noté : vous acceptez la version {number} du {name}. Merci !"
MSG_ALREADY_ACCEPTED = "Vous aviez déjà accepté la version en vigueur du {name} : rien à refaire."
MSG_NOT_PUBLISHED = "Ce règlement n'est plus publié."

#: The command, its option naming the article breached, and the one naming the member.
WARN_COMMAND = "avertir"
ARTICLE_OPTION = "article"
MEMBER_OPTION = "membre"


def _choices(found: PublishedArticle, infractions: list[Infraction] | None) -> list[tuple]:
    """An article and its breaches as choices: each value sent and name shown.

    Args:
        found: The article in force.
        infractions: The member's infractions, for the sanction planned (None: no member yet).

    Returns:
        ``(value, name)`` pairs, the article first.
    """
    article_id = found.article["id"]
    choices = [(str(article_id), article_name(found.document, found.number, found.article))]
    for breach in found.article.get("breaches", []):
        name = f"{article_label(found.document, found.number)} · {breach['label']}"
        if infractions is not None:
            plan = plan_sanction(infractions, article_id, breach)
            name += f" → {time_name(plan.occurrence)} : {sanction_name(plan.step)}"
        choices.append((f"{article_id}:{breach['id']}", name))
    return choices


class RulesInteractionService:
    """Answer the rules channel's « Détail » and « J'accepte », and offer the articles to ``/avertir``."""

    def __init__(self, rules_service=None, user_service=None, moderation_service=None):
        self.rules = rules_service or RulesService()
        self.users = user_service or UserService()
        self.moderation = moderation_service or ModerationService(rules_service=self.rules)

    @staticmethod
    def handles(payload: dict) -> bool:
        """Whether an interaction is a click on « Détail » or « J'accepte », or ``/avertir``'s article
        being typed.

        Args:
            payload: The interaction from Discord.

        Returns:
            True for one this service answers.
        """
        data = payload.get("data") or {}
        if payload.get("type") == AUTOCOMPLETE:
            option = focused_option(payload) or {}
            return data.get("name") == WARN_COMMAND and option.get("name") == ARTICLE_OPTION
        custom_id = data.get("custom_id") or ""
        return payload.get("type") == MESSAGE_COMPONENT and custom_id.startswith(
            (f"{RULES_PREFIX}:", f"{RULES_ACCEPT_PREFIX}:")
        )

    def handle(self, payload: dict) -> dict:
        """Show the article in full, record an acceptance, or offer the articles matching what is
        typed.

        Args:
            payload: The (signature-checked) interaction from Discord.

        Returns:
            The interaction response: a message only its sender sees, or the choices.
        """
        if payload.get("type") == AUTOCOMPLETE:
            return self._offer_articles(payload)
        prefix, raw = payload["data"]["custom_id"].split(":", 1)
        if prefix == RULES_ACCEPT_PREFIX:
            return self._accept(payload, raw)
        found = self.rules.published_article(int(raw)) if raw.isdigit() else None
        if found is None:
            return private_answer(MSG_GONE.format(url=rules_url(RULES_GENERAL)))
        return private_answer(
            "",
            embeds=[detail_embed(found.document, found.number, found.article)],
        )

    def _accept(self, payload: dict, document: str) -> dict:
        """Record that the reader accepts a document's version in force.

        Args:
            payload: The interaction from Discord.
            document: Which rules.

        Returns:
            A message only the reader sees.
        """
        if document not in RULES_DOCUMENTS:
            return private_answer(MSG_NOT_PUBLISHED)
        account = (payload.get("member") or {}).get("user") or payload.get("user") or {}
        user, _ = self.users.get_or_create(
            str(account["id"]),
            name=account.get("global_name") or account.get("username") or USER_PLACEHOLDER_NAME,
            username=account.get("username"),
            fetch_profile=False,
        )
        try:
            version, new = self.rules.accept(user.id, document)
        except NotFoundError:
            return private_answer(MSG_NOT_PUBLISHED)
        name = RULES_NAMES[document]
        if not new:
            return private_answer(MSG_ALREADY_ACCEPTED.format(name=name))
        return private_answer(MSG_ACCEPTED.format(number=version.number, name=name))

    def _offer_articles(self, payload: dict) -> dict:
        """The articles in force and their breaches whose name holds every word typed (« mj 2 »,
        « respect »).

        The sanction planned for the chosen member reads their infractions: offered to admins only.

        Args:
            payload: The interaction: what is typed so far, and the member if already chosen.

        Returns:
            The choices: the name shown, the article's id (and the breach's) sent.
        """
        words = normalize(str((focused_option(payload) or {}).get("value") or "")).split()
        options = (payload.get("data") or {}).get("options") or []
        member = next((o.get("value") for o in options if o.get("name") == MEMBER_OPTION), None)
        infractions = (
            self.moderation.list_for_user(str(member))
            if member and is_admin_interaction(payload)
            else None
        )
        choices = [
            {"name": clip(name, DISCORD_NAME_MAX), "value": value}
            for found in self.rules.published_articles()
            for value, name in _choices(found, infractions)
            if all(word in normalize(name) for word in words)
        ]
        return choices_answer(choices[:DISCORD_AUTOCOMPLETE_MAX])
