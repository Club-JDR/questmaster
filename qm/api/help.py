"""The help centre: read and searched by anyone (``/help/``), kept by ``help.manage``.

The admins' guide (audience ``admin``) is read and found by the admins alone: the caller's live
roles decide (``HelpService.user_reads_admin_guide``).
"""

from flask import Blueprint, g, jsonify, request

from core.models import HelpArticle
from core.permissions import HELP_MANAGE
from core.services.help import HelpHit, HelpService
from core.services.setting import SettingsService
from core.utils.command_links import link_commands
from core.utils.discord_channels import link_channels
from core.web.markdown import render_markdown
from qm.api.auth import (
    api_login_optional,
    api_permission_required,
    load_current_user,
    not_while_viewing_as,
)
from qm.api.schemas import (
    help_article_schema,
    help_bulk_schema,
    help_feedback_schema,
    help_order_schema,
    help_settings_schema,
    load_json_body,
)

help_bp = Blueprint("api_help", __name__)

help_service = HelpService()


def _command_names() -> frozenset[str]:
    """The slash commands registered on Discord (those typed, not those of the Apps menu)."""
    from qm.cli import SLASH_COMMANDS  # the CLI's definitions, imported when first needed

    return frozenset(c["name"] for c in SLASH_COMMANDS if c.get("type", 1) == 1)


def markdown_html(text: str, base_url: str = "") -> str:
    """A text's Markdown as HTML, for a page.

    A channel it names (``<#id|Label>``) links to it on Discord; a command written as code
    (`` `/signaler` ``) links to its help.

    Args:
        text: Markdown.
        base_url: QuestMaster's address, for a page served elsewhere (the public site).

    Returns:
        Sanitized HTML.
    """
    guild = SettingsService().get("DISCORD_GUILD_ID")
    rendered = str(render_markdown(link_channels(text or "", guild)))
    return link_commands(rendered, _command_names(), base_url)


def _with_admin() -> bool:
    """Whether the caller reads the admins' guide (a visitor does not)."""
    return HelpService.user_reads_admin_guide(load_current_user() if g.current_user else None)


def _summary_json(article: HelpArticle) -> dict:
    """An article in a list (the ``HelpArticleSummary`` schema)."""
    return {
        "slug": article.slug,
        "source": article.source,
        "title": article.title,
        "summary_html": markdown_html(article.summary),
        "category": article.category,
        "audience": article.audience,
        "link_path": article.link_path,
    }


def _hit_json(hit: HelpHit) -> dict:
    return {**_summary_json(hit.article), "rank": round(hit.rank, 4)}


def _admin_json(article: HelpArticle) -> dict:
    """An article whole, for its admins (the ``HelpArticleAdmin`` schema)."""
    return article.to_dict()


@help_bp.route("/help/", methods=["GET"])
@api_login_optional
def help_index():
    """The help centre: every published article the caller may read, and those put forward.

    With how members get the GM role, for the Discord commands page (``/role-mj``).

    Returns:
        JSON ``HelpIndex``.
    """
    with_admin = _with_admin()
    return jsonify(
        {
            "articles": [
                _summary_json(a) for a in help_service.list_published(with_admin=with_admin)
            ],
            "featured": [a.slug for a in help_service.featured(with_admin=with_admin)],
            "gm_role_mode": SettingsService().get_gm_role_mode(),
        }
    )


@help_bp.route("/help/search/", methods=["GET"])
@api_login_optional
def help_search():
    """The articles answering a question, best first.

    Query parameters:
        q: The question (2 characters at least, else nothing).
        record: ``1`` to keep the question for the admins when nothing answers it (the
            help centre's search, once typing stopped).

    Returns:
        JSON array of ``HelpSearchHit``.
    """
    question = request.args.get("q", "")
    hits = help_service.search(question, with_admin=_with_admin())
    if not hits and request.args.get("record") == "1":
        help_service.record_unanswered(question, address=request.remote_addr)
    return jsonify([_hit_json(hit) for hit in hits])


@help_bp.route("/help/<slug>/", methods=["GET"])
@api_login_optional
def help_article(slug):
    """A published article, with its related ones.

    Args:
        slug: Its address.

    Returns:
        JSON ``HelpArticle``.

    Raises:
        NotFoundError: If there is none, it is a draft, or of the admins' guide for another.
    """
    with_admin = _with_admin()
    article = help_service.get_published(slug, with_admin=with_admin)
    related = help_service.related(article, with_admin=with_admin)
    return jsonify(
        {
            **_summary_json(article),
            "body_html": markdown_html(article.body_md),
            "updated_at": article.updated_at.isoformat(),
            "related": [_summary_json(a) for a in related],
        }
    )


@help_bp.route("/help/<slug>/feedback/", methods=["POST"])
@api_login_optional
def help_feedback(slug):
    """Answer « Cette réponse vous a-t-elle aidé ? », without a name.

    Args:
        slug: The article.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If there is no such published article.
        RateLimitedError: If the client answered too often.
    """
    data = load_json_body(help_feedback_schema)
    help_service.give_feedback(
        slug, data["helpful"], request.remote_addr, with_admin=_with_admin()
    )
    return "", 204


@help_bp.route("/help-articles/", methods=["GET"])
@api_permission_required(HELP_MANAGE)
def list_help_articles():
    """Every article, drafts included.

    Returns:
        JSON array of ``HelpArticleAdmin``, FAQ first, by position.
    """
    return jsonify([_admin_json(a) for a in help_service.list_all()])


@help_bp.route("/help-articles/", methods=["POST"])
@api_permission_required(HELP_MANAGE)
@not_while_viewing_as
def create_help_article():
    """Write an article of the FAQ, at its end.

    Returns:
        Tuple of (JSON ``HelpArticleAdmin``, 201).

    Raises:
        ValidationError: If a field is refused, or the address taken (``SLUG_TAKEN``).
    """
    data = load_json_body(help_article_schema)
    return jsonify(_admin_json(help_service.create(data))), 201


@help_bp.route("/help-articles/order/", methods=["PUT"])
@api_permission_required(HELP_MANAGE)
@not_while_viewing_as
def reorder_help_articles():
    """Put the FAQ's articles in a new order.

    Returns:
        JSON array of ``HelpArticleAdmin``, in the new order.

    Raises:
        ValidationError: If the ids are not exactly the FAQ's.
    """
    data = load_json_body(help_order_schema)
    return jsonify([_admin_json(a) for a in help_service.reorder(data["ids"])])


@help_bp.route("/help-articles/bulk/", methods=["POST"])
@api_permission_required(HELP_MANAGE)
@not_while_viewing_as
def bulk_update_help_articles():
    """Publish or not, put forward or not, several FAQ articles at once.

    Returns:
        JSON array of ``HelpArticleAdmin``, FAQ first, by position.

    Raises:
        ValidationError: If an id is not an FAQ article's, or nothing changes.
    """
    data = load_json_body(help_bulk_schema)
    ids = data.pop("ids")
    return jsonify([_admin_json(a) for a in help_service.update_many(ids, data)])


@help_bp.route("/help-articles/<int:article_id>/", methods=["GET"])
@api_permission_required(HELP_MANAGE)
def get_help_article(article_id):
    """An article, draft or not.

    Args:
        article_id: The article.

    Returns:
        JSON ``HelpArticleAdmin``.

    Raises:
        NotFoundError: If it does not exist.
    """
    return jsonify(_admin_json(help_service.get(article_id)))


@help_bp.route("/help-articles/<int:article_id>/", methods=["PATCH"])
@api_permission_required(HELP_MANAGE)
@not_while_viewing_as
def update_help_article(article_id):
    """Change an article: any field of the FAQ's, the search settings of the guide's.

    Args:
        article_id: The article.

    Returns:
        JSON ``HelpArticleAdmin``.

    Raises:
        NotFoundError: If it does not exist.
        ValidationError: If a field is refused (``HELP_GUIDE_READ_ONLY`` for a guide's text).
    """
    data = load_json_body(help_article_schema, partial=True)
    return jsonify(_admin_json(help_service.update(article_id, data)))


@help_bp.route("/help-articles/<int:article_id>/", methods=["DELETE"])
@api_permission_required(HELP_MANAGE)
@not_while_viewing_as
def delete_help_article(article_id):
    """Delete an article of the FAQ.

    Args:
        article_id: The article.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If it does not exist.
        ValidationError: If it is a guide article (``HELP_GUIDE_READ_ONLY``).
    """
    help_service.delete(article_id)
    return "", 204


@help_bp.route("/help-settings/", methods=["GET"])
@api_permission_required(HELP_MANAGE)
def get_help_settings():
    """The search settings shared by every article.

    Returns:
        JSON ``HelpSettings``.
    """
    return jsonify({"synonyms": help_service.synonyms_text()})


@help_bp.route("/help-settings/", methods=["PUT"])
@api_permission_required(HELP_MANAGE)
@not_while_viewing_as
def update_help_settings():
    """Replace the club's synonyms (one group per line, commas between).

    Returns:
        JSON ``HelpSettings``.

    Raises:
        ValidationError: If the text is too long.
    """
    data = load_json_body(help_settings_schema)
    return jsonify({"synonyms": help_service.set_synonyms(data["synonyms"], g.api_user.id)})


@help_bp.route("/help-settings/try/", methods=["GET"])
@api_permission_required(HELP_MANAGE)
def try_help_search():
    """What a question finds, drafts included, with each article's rank (nothing recorded).

    Query parameters:
        q: The question.

    Returns:
        JSON array of ``HelpTryHit``.
    """
    hits = help_service.search(request.args.get("q", ""), published_only=False, with_admin=True)
    return jsonify(
        [
            {**_hit_json(hit), "id": hit.article.id, "published": hit.article.published}
            for hit in hits
        ]
    )


@help_bp.route("/help-unanswered/", methods=["GET"])
@api_permission_required(HELP_MANAGE)
def list_help_unanswered():
    """The questions the search found nothing for, without who asked them.

    Returns:
        JSON array of ``HelpUnanswered``, most asked first.
    """
    return jsonify([row.to_dict() for row in help_service.list_unanswered()])


@help_bp.route("/help-unanswered/<int:search_id>/", methods=["DELETE"])
@api_permission_required(HELP_MANAGE)
@not_while_viewing_as
def forget_help_unanswered(search_id):
    """Remove a question from the list, once dealt with.

    Args:
        search_id: Its row.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If it is not listed.
    """
    help_service.forget_unanswered(search_id)
    return "", 204
