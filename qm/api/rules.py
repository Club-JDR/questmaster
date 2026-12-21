"""The club's rules: read by anyone (``/rules/<document>/``), written by ``rules.manage``."""

from flask import Blueprint, g, jsonify

from config.constants import RULES_NAMES, RULES_PATHS
from core.models import RuleArticle, RuleVersion
from core.permissions import RULES_MANAGE
from core.services.rules import RulesDraft, RulesService
from core.utils.rules_message import article_label, rules_anchor, sanction_name
from qm.api.auth import (
    api_login_optional,
    api_login_required,
    api_permission_required,
    not_while_viewing_as,
)
from qm.api.help import markdown_html
from qm.api.schemas import (
    load_json_body,
    rule_article_schema,
    rules_order_schema,
    rules_publish_schema,
)

rules_bp = Blueprint("api_rules", __name__)

rules_service = RulesService()


def _version_json(version: RuleVersion | None) -> dict | None:
    """A version's number and date (the ``RulesVersionInfo`` schema)."""
    if version is None:
        return None
    return {"number": version.number, "published_at": version.published_at.isoformat()}


@rules_bp.route("/rules/<document>/acceptance/", methods=["POST"])
@api_login_required
@not_while_viewing_as
def accept_rules(document):
    """The caller accepts a document's version in force.

    Args:
        document: ``general`` or ``gm``.

    Returns:
        JSON ``RulesAcceptance``: the version accepted, and whether it was already.

    Raises:
        NotFoundError: If the document is unknown or was never published.
    """
    version, new = rules_service.accept(g.current_user["sub"], document)
    return jsonify({"document": document, "number": version.number, "already": not new})


def _article_json(article: RuleArticle) -> dict:
    """An article of the draft (the ``RuleArticle`` schema)."""
    return article.to_dict()


def _draft_json(draft: RulesDraft) -> dict:
    """A document for its admins (the ``RulesDraft`` schema)."""
    return {
        "document": draft.document,
        "name": RULES_NAMES[draft.document],
        "path": RULES_PATHS[draft.document],
        "version": _version_json(draft.version),
        "changes": draft.changes,
        "articles": [_article_json(a) for a in draft.articles],
    }


def _breaches_json(article: dict) -> list[dict]:
    """An article's sanctions table, as a page shows it (``RuleBreachPublished``)."""
    return [
        {
            "id": breach["id"],
            "label": breach["label"],
            "steps": [
                {"level": step["level"], "name": sanction_name(step)} for step in breach["steps"]
            ],
        }
        for breach in article.get("breaches", [])
    ]


def rules_page_json(document: str, base_url: str = "") -> dict:
    """A document's version in force, as a page shows it (the ``RulesPage`` schema).

    Args:
        document: ``general`` or ``gm``.
        base_url: QuestMaster's address, for the public site (its commands' help links).

    Returns:
        The page's JSON.
    """
    version = rules_service.published(document)
    return {
        "document": document,
        "name": RULES_NAMES[document],
        **_version_json(version),
        "articles": [
            {
                "id": article["id"],
                "anchor": rules_anchor(document, number),
                "label": article_label(document, number),
                "emoji": article["emoji"],
                "title": article["title"],
                "body_html": markdown_html(article["body_md"], base_url),
                "breaches": _breaches_json(article),
            }
            for number, article in enumerate(version.articles, start=1)
        ],
    }


@rules_bp.route("/rules/<document>/", methods=["GET"])
@api_login_optional
def published_rules(document):
    """A document as its version in force has it, for anyone.

    Args:
        document: ``general`` or ``gm``.

    Returns:
        JSON ``RulesPage``.

    Raises:
        NotFoundError: If the document is unknown or was never published.
    """
    return jsonify(rules_page_json(document))


@rules_bp.route("/rule-documents/<document>/", methods=["GET"])
@api_permission_required(RULES_MANAGE)
def get_rules_draft(document):
    """A document's draft, its version in force and what publishing would change.

    Args:
        document: ``general`` or ``gm``.

    Returns:
        JSON ``RulesDraft``.

    Raises:
        NotFoundError: If the document is unknown.
    """
    return jsonify(_draft_json(rules_service.draft(document)))


@rules_bp.route("/rule-documents/<document>/articles/", methods=["POST"])
@api_permission_required(RULES_MANAGE)
@not_while_viewing_as
def create_rule_article(document):
    """Add an article at the end of a document's draft.

    Args:
        document: ``general`` or ``gm``.

    Returns:
        Tuple of (JSON ``RuleArticle``, 201).

    Raises:
        NotFoundError: If the document is unknown.
        ValidationError: If a field is refused, or the document full (``RULES_FULL``).
    """
    data = load_json_body(rule_article_schema)
    return jsonify(_article_json(rules_service.create(document, data))), 201


@rules_bp.route("/rule-documents/<document>/order/", methods=["PUT"])
@api_permission_required(RULES_MANAGE)
@not_while_viewing_as
def reorder_rule_articles(document):
    """Put a document's articles in a new order.

    Args:
        document: ``general`` or ``gm``.

    Returns:
        JSON ``RulesDraft``.

    Raises:
        NotFoundError: If the document is unknown.
        ValidationError: If the ids are not exactly the document's.
    """
    data = load_json_body(rules_order_schema)
    return jsonify(_draft_json(rules_service.reorder(document, data["ids"])))


@rules_bp.route("/rule-documents/<document>/publish/", methods=["POST"])
@api_permission_required(RULES_MANAGE)
@not_while_viewing_as
def publish_rules(document):
    """Publish the draft as the next version; the page and the Discord channel follow.

    Args:
        document: ``general`` or ``gm``.

    Returns:
        JSON ``RulesDraft``.

    Raises:
        NotFoundError: If the document is unknown.
        ValidationError: If the draft is empty (``RULES_EMPTY``) or unchanged
            (``RULES_UNCHANGED``).
    """
    body = load_json_body(rules_publish_schema, optional=True)
    draft = rules_service.publish(document, g.api_user.id, body["ask_acceptance"])
    return jsonify(_draft_json(draft))


@rules_bp.route("/rule-articles/<int:article_id>/", methods=["GET"])
@api_permission_required(RULES_MANAGE)
def get_rule_article(article_id):
    """An article of the draft.

    Args:
        article_id: The article.

    Returns:
        JSON ``RuleArticle``.

    Raises:
        NotFoundError: If it does not exist.
    """
    return jsonify(_article_json(rules_service.get(article_id)))


@rules_bp.route("/rule-articles/<int:article_id>/", methods=["PATCH"])
@api_permission_required(RULES_MANAGE)
@not_while_viewing_as
def update_rule_article(article_id):
    """Change an article of the draft.

    Args:
        article_id: The article.

    Returns:
        JSON ``RuleArticle``.

    Raises:
        NotFoundError: If it does not exist.
        ValidationError: If a field is refused.
    """
    data = load_json_body(rule_article_schema, partial=True)
    return jsonify(_article_json(rules_service.update(article_id, data)))


@rules_bp.route("/rule-articles/<int:article_id>/", methods=["DELETE"])
@api_permission_required(RULES_MANAGE)
@not_while_viewing_as
def delete_rule_article(article_id):
    """Remove an article from the draft (the versions published keep it).

    Args:
        article_id: The article.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If it does not exist.
    """
    rules_service.delete(article_id)
    return "", 204
