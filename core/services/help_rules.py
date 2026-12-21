"""The published rules in the help centre: each article of a version in force, searched with the rest.

Copied at each publication (``RulesService.publish``), read-only there like the guide's: the
admins add other wordings and put an article forward, which a publication keeps. A result leads
to the article on the rules' page.
"""

from config.constants import (
    HELP_AUDIENCE_ALL,
    HELP_AUDIENCE_GM,
    HELP_SOURCE_RULES,
    HELP_SUMMARY_MAX_LENGTH,
    RULES_GM,
    RULES_NAMES,
)
from core.models import HelpArticle, RuleVersion
from core.repositories.help import HelpArticleRepository
from core.services.help import article_search_texts
from core.utils.discord_components import clip
from core.utils.rules_message import article_label, rules_path
from core.utils.timezone import now_utc


def rules_slug(document: str, article_id: int) -> str:
    """An article's address in the help centre.

    Args:
        document: Which rules.
        article_id: The rules' article.

    Returns:
        ``reglement-<id>``, or ``reglement-mj-<id>`` for the GMs'.
    """
    return f"reglement-{'mj-' if document == RULES_GM else ''}{article_id}"


def _summary(article: dict) -> str:
    """Its short version, else the start of its full text."""
    if article["summary"]:
        return article["summary"]
    return clip(article["body_md"].split("\n\n", 1)[0], HELP_SUMMARY_MAX_LENGTH)


def index_rules(version: RuleVersion, repository: HelpArticleRepository | None = None) -> None:
    """Make the help centre's copy of a document match its new version (no commit).

    Args:
        version: The version just published.
        repository: The help articles' repository.
    """
    repo = repository or HelpArticleRepository()
    prefix = rules_slug(version.document, 0)[:-1]
    current = {
        a.slug: a
        for a in repo.get_all()
        if a.source == HELP_SOURCE_RULES and a.slug.removeprefix(prefix).isdigit()
    }
    kept = set()
    for number, rule in enumerate(version.articles, start=1):
        slug = rules_slug(version.document, rule["id"])
        kept.add(slug)
        article = current.get(slug) or HelpArticle(slug=slug, source=HELP_SOURCE_RULES)
        article.title = f"{article_label(version.document, number)} – {rule['title']}"
        article.summary = _summary(rule)
        article.body_md = rule["body_md"]
        article.category = RULES_NAMES[version.document]
        article.audience = HELP_AUDIENCE_GM if version.document == RULES_GM else HELP_AUDIENCE_ALL
        article.link_path = rules_path(version.document, number)
        article.position, article.published, article.discord = number, True, False
        article.updated_at = now_utc()
        article_search_texts(article)
        if slug not in current:
            repo.add(article)
    for slug, article in current.items():
        if slug not in kept:
            repo.delete(article)
