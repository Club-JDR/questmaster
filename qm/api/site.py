"""Public site content: home page, pages, news and redirections (``site.edit``).

Thin controllers over ``ContentService``, which owns slugs, nesting, the
redirection of moved published content and the publish rule: without
``site.publish`` the status stays as it was (a new content stays a draft) —
compare the requested status with the answered one to tell the editor.
What visitors see needs ``site.publish``: changing published content
(``PUBLISH_REQUIRED`` otherwise), deleting content, the redirections and the
home page's texts (``HomeContentService``).

Pages and articles are written as a whole (``PUT``): the service validates
every field together (slug from the title, parent rules, SEO).
"""

from datetime import datetime

from flask import Blueprint, current_app, g, jsonify, request

from config.constants import (
    CONTENT_KIND_PAGE,
    CONTENT_KIND_POST,
    CONTENT_STATUS_PUBLISHED,
    CONTENT_STATUSES,
)
from core.exceptions import ValidationError
from core.models import Page, Post, Redirect
from core.permissions import SITE_EDIT, SITE_PUBLISH
from core.repositories.list_filters import ContentFilters
from core.services.content import ContentService, SeoDraft, post_path
from core.services.home_content import HomeContentService
from core.services.post_announcement import PostAnnouncementService
from core.services.post_template import PostTemplateService
from core.utils.preview import make_preview_token
from qm.api.auth import api_permission_required
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.query_args import bounds_arg, choices_arg, flag_arg, search_arg, text_arg
from qm.api.schemas import (
    load_json_body,
    page_schema,
    post_schema,
    post_template_schema,
    redirect_schema,
    site_home_schema,
)

site_bp = Blueprint("api_site", __name__, url_prefix="/site")

content_service = ContentService()
home_content_service = HomeContentService()
post_template_service = PostTemplateService()
post_announcement_service = PostAnnouncementService()


def _can_publish() -> bool:
    return g.api_user.has_permission(SITE_PUBLISH)


def _content_filters(*, pages: bool) -> ContentFilters:
    """The list filters of the site's pages (``pages``) or articles, from the query string.

    Args:
        pages: Read the pages' filters (``in_menu``), else the articles' (``author``).

    Returns:
        The filters.

    Raises:
        ValidationError: If the status, ``in_menu`` or a SEO bound is invalid.
    """
    statuses = choices_arg("status", CONTENT_STATUSES)
    return ContentFilters(
        search=search_arg(),
        status=statuses[0] if len(statuses) == 1 else None,
        in_menu=flag_arg("in_menu") if pages else None,
        author=None if pages else text_arg("author"),
        seo=bounds_arg("min_seo", "max_seo"),
    )


def _content_dict(content: Page | Post, *, detail: bool = False) -> dict:
    """Serialise a page or an article.

    Args:
        content: Page or Post instance.
        detail: Also give the signed preview URL and, once published, the public URL.

    Returns:
        The content's columns with its public ``path`` and its last editor; a
        page tells whether it has sub-pages, an article gives its author.
    """
    is_page = isinstance(content, Page)
    path = content.path if is_page else post_path(content.slug)
    data = {
        **content.to_dict(),
        "path": path,
        "updated_by": _public(content.updated_by),
    }
    if is_page:
        data["has_children"] = bool(content.children)
    else:
        data["author"] = _public(content.author)
    if detail:
        site = current_app.config["SITE_BASE_URL"]
        kind = CONTENT_KIND_PAGE if is_page else CONTENT_KIND_POST
        token = make_preview_token(kind, content.id, current_app.config["SITE_PREVIEW_SECRET"])
        data["preview_url"] = f"{site}/apercu/{token}/"
        data["public_url"] = (
            f"{site}{path}" if content.status == CONTENT_STATUS_PUBLISHED else None
        )
    return data


def _public(user) -> dict | None:
    return user.to_public_dict() if user is not None else None


def _redirect_dict(item: Redirect) -> dict:
    return item.to_dict()


# ---------------------------------------------------------------------------
# Home page
# ---------------------------------------------------------------------------


@site_bp.route("/home/", methods=["GET"])
@api_permission_required(SITE_EDIT)
def get_home():
    """Get the home page's editable texts.

    Returns:
        JSON of the fields, each edited or default (``SiteHome``).
    """
    return jsonify(home_content_service.get())


@site_bp.route("/home/", methods=["PATCH"])
@api_permission_required(SITE_PUBLISH)
def update_home():
    """Change the home page's texts, shown at once; only the fields sent change.

    Returns:
        JSON of every field after the change.

    Raises:
        ValidationError: If a text is too long or the donation link is not an
            absolute https URL (nothing is then changed).
    """
    home_content_service.update(load_json_body(site_home_schema), g.api_user.id)
    return jsonify(home_content_service.get())


@site_bp.route("/home/preview/", methods=["POST"])
@api_permission_required(SITE_PUBLISH)
def preview_home():
    """Preview the home page with texts that are not saved.

    Returns:
        Tuple of (JSON ``{"preview_url": url}``, 201): a page of the site, open to
        whoever has the link, for an hour.

    Raises:
        ValidationError: Same rules as changing the texts.
    """
    token = home_content_service.create_preview(load_json_body(site_home_schema))
    url = f"{current_app.config['SITE_BASE_URL']}/apercu/accueil/{token}/"
    return jsonify({"preview_url": url}), 201


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------


@site_bp.route("/pages/", methods=["GET"])
@api_permission_required(SITE_EDIT)
def list_pages():
    """List the site's pages, paginated.

    Query parameters:
        page, per_page: Pagination.
        search: Matched against the title and the slug.
        status: Keep one status (``draft``, ``published``).
        in_menu: ``true``: the pages shown in the menu; ``false``: the others.
        min_seo, max_seo: Last SEO score bounds (included; unscored pages left out).

    Returns:
        Paginated JSON envelope of pages.

    Raises:
        ValidationError: If a filter is invalid.
    """
    page, per_page = parse_pagination_args()
    pagination = content_service.list_pages_paginated(
        page=page, per_page=per_page, filters=_content_filters(pages=True)
    )
    return paginated_response(
        [_content_dict(p) for p in pagination.items], pagination.total, page, per_page
    )


@site_bp.route("/pages/", methods=["POST"])
@api_permission_required(SITE_EDIT)
def create_page():
    """Create a page (a draft without ``site.publish``).

    Returns:
        Tuple of (JSON page, 201).

    Raises:
        ValidationError: If a field is invalid, the slug is taken or reserved,
            or the parent is not allowed.
    """
    data = load_json_body(page_schema)
    page = content_service.create_page(data, g.api_user.id, _can_publish())
    return jsonify(_content_dict(page, detail=True)), 201


@site_bp.route("/pages/<int:page_id>/", methods=["GET"])
@api_permission_required(SITE_EDIT)
def get_page(page_id):
    """Get a page, whatever its status, with its preview URL.

    Args:
        page_id: Page ID.

    Returns:
        JSON page.

    Raises:
        NotFoundError: If the page does not exist.
    """
    return jsonify(_content_dict(content_service.get_page(page_id), detail=True))


@site_bp.route("/pages/<int:page_id>/", methods=["PUT"])
@api_permission_required(SITE_EDIT)
def update_page(page_id):
    """Replace a page; moving a published page redirects its old URL.

    Args:
        page_id: Page ID.

    Returns:
        JSON page.

    Raises:
        NotFoundError: If the page does not exist.
        ValidationError: Same rules as creating.
        UnauthorizedError: ``PUBLISH_REQUIRED``, published and no ``site.publish``.
    """
    data = load_json_body(page_schema)
    page = content_service.update_page(page_id, data, g.api_user.id, _can_publish())
    return jsonify(_content_dict(page, detail=True))


@site_bp.route("/pages/<int:page_id>/", methods=["DELETE"])
@api_permission_required(SITE_PUBLISH)
def delete_page(page_id):
    """Delete a page without sub-pages (``site.publish``).

    Args:
        page_id: Page ID.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If the page does not exist.
        ValidationError: ``HAS_CHILDREN`` if it still has sub-pages.
    """
    content_service.delete_page(page_id)
    return "", 204


@site_bp.route("/pages/parent-choices/", methods=["GET"])
@api_permission_required(SITE_EDIT)
def list_parent_choices():
    """List the pages a page may be filed under (top-level pages).

    Query parameters:
        exclude: ID of the page being edited (left out).

    Returns:
        JSON array of pages.
    """
    exclude = request.args.get("exclude", type=int)
    page = content_service.get_page(exclude) if exclude else None
    return jsonify([_content_dict(p) for p in content_service.list_parent_choices(page)])


# ---------------------------------------------------------------------------
# SEO checks
# ---------------------------------------------------------------------------


def _content_ref(content: Page | Post) -> dict:
    """Name another content for the editor (the ``SiteContentRef`` schema)."""
    is_page = isinstance(content, Page)
    return {
        "kind": CONTENT_KIND_PAGE if is_page else CONTENT_KIND_POST,
        "id": content.id,
        "title": content.title,
        "path": content.path if is_page else post_path(content.slug),
    }


@site_bp.route("/seo-check/", methods=["GET"])
@api_permission_required(SITE_EDIT)
def seo_check():
    """Find the other contents sharing what the editor types (asked while typing).

    Query parameters:
        kind: ``page`` or ``post`` (required).
        id: The edited content, left out of the answer.
        title, slug, parent_id, seo_title, focus_keyphrase: The form's values.

    Returns:
        JSON with ``slug``, ``seo_title`` and ``focus_keyphrase``: the other
        contents sharing each.

    Raises:
        ValidationError: If the kind is unknown.
    """
    draft = SeoDraft(
        kind=text_arg("kind") or "",
        content_id=request.args.get("id", type=int),
        title=text_arg("title") or "",
        slug=text_arg("slug"),
        parent_id=request.args.get("parent_id", type=int),
        seo_title=text_arg("seo_title"),
        focus_keyphrase=text_arg("focus_keyphrase"),
    )
    found = content_service.find_seo_duplicates(draft)
    return jsonify(
        {
            "slug": [_content_ref(c) for c in found.slug],
            "seo_title": [_content_ref(c) for c in found.seo_title],
            "focus_keyphrase": [_content_ref(c) for c in found.focus_keyphrase],
        }
    )


# ---------------------------------------------------------------------------
# News articles
# ---------------------------------------------------------------------------


@site_bp.route("/posts/", methods=["GET"])
@api_permission_required(SITE_EDIT)
def list_posts():
    """List the news articles (every status), paginated.

    Query parameters:
        page, per_page: Pagination.
        search: Matched against the title and the slug.
        status: Keep one status (``draft``, ``published``).
        author: Text the author's name contains.
        min_seo, max_seo: Last SEO score bounds (included; unscored articles left out).

    Returns:
        Paginated JSON envelope of articles.

    Raises:
        ValidationError: If a filter is invalid.
    """
    page, per_page = parse_pagination_args()
    pagination = content_service.list_posts_paginated(
        page=page, per_page=per_page, filters=_content_filters(pages=False)
    )
    return paginated_response(
        [_content_dict(p) for p in pagination.items], pagination.total, page, per_page
    )


@site_bp.route("/posts/", methods=["POST"])
@api_permission_required(SITE_EDIT)
def create_post():
    """Create a news article (a published one without a date is dated now).

    Returns:
        Tuple of (JSON article, 201).

    Raises:
        ValidationError: If a field is invalid or the slug is taken.
    """
    data = load_json_body(post_schema)
    post = content_service.create_post(data, g.api_user.id, _can_publish())
    return jsonify(_content_dict(post, detail=True)), 201


@site_bp.route("/posts/<int:post_id>/", methods=["GET"])
@api_permission_required(SITE_EDIT)
def get_post(post_id):
    """Get a news article, whatever its status, with its preview URL.

    Args:
        post_id: Post ID.

    Returns:
        JSON article.

    Raises:
        NotFoundError: If the article does not exist.
    """
    return jsonify(_content_dict(content_service.get_post(post_id), detail=True))


@site_bp.route("/posts/<int:post_id>/", methods=["PUT"])
@api_permission_required(SITE_EDIT)
def update_post(post_id):
    """Replace a news article; renaming a published one redirects its old URL.

    Args:
        post_id: Post ID.

    Returns:
        JSON article.

    Raises:
        NotFoundError: If the article does not exist.
        ValidationError: Same rules as creating.
        UnauthorizedError: ``PUBLISH_REQUIRED``, published and no ``site.publish``.
    """
    data = load_json_body(post_schema)
    post = content_service.update_post(post_id, data, g.api_user.id, _can_publish())
    return jsonify(_content_dict(post, detail=True))


@site_bp.route("/posts/<int:post_id>/", methods=["DELETE"])
@api_permission_required(SITE_PUBLISH)
def delete_post(post_id):
    """Delete a news article (``site.publish``).

    Args:
        post_id: Post ID.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If the article does not exist.
    """
    content_service.delete_post(post_id)
    return "", 204


@site_bp.route("/announce-channels/", methods=["GET"])
@api_permission_required(SITE_EDIT)
def list_announce_channels():
    """List where an article may be announced on Discord.

    Returns:
        JSON ``{"has_default": bool, "channels": [...]}``.
    """
    return jsonify(post_announcement_service.channels(g.api_user.id))


# ---------------------------------------------------------------------------
# Templates of the articles
# ---------------------------------------------------------------------------


@site_bp.route("/post-templates/", methods=["GET"])
@api_permission_required(SITE_EDIT)
def list_post_templates():
    """List the articles' templates.

    Returns:
        JSON list, by name.
    """
    return jsonify([template.to_dict() for template in post_template_service.get_all()])


@site_bp.route("/post-templates/", methods=["POST"])
@api_permission_required(SITE_EDIT)
def create_post_template():
    """Create a template.

    Returns:
        Tuple of (JSON template, 201).

    Raises:
        ValidationError: If a field is invalid, or a placeholder unknown.
    """
    template = post_template_service.create(load_json_body(post_template_schema))
    return jsonify(template.to_dict()), 201


@site_bp.route("/post-templates/<int:template_id>/", methods=["GET"])
@api_permission_required(SITE_EDIT)
def get_post_template(template_id):
    """Get a template, as written.

    Args:
        template_id: Template ID.

    Returns:
        JSON template.

    Raises:
        NotFoundError: If the template does not exist.
    """
    return jsonify(post_template_service.get(template_id).to_dict())


@site_bp.route("/post-templates/<int:template_id>/", methods=["PUT"])
@api_permission_required(SITE_EDIT)
def update_post_template(template_id):
    """Replace a template; the articles made from it stay as they are.

    Args:
        template_id: Template ID.

    Returns:
        JSON template.

    Raises:
        NotFoundError: If the template does not exist.
        ValidationError: Same rules as creating.
    """
    data = load_json_body(post_template_schema)
    return jsonify(post_template_service.update(template_id, data).to_dict())


@site_bp.route("/post-templates/<int:template_id>/", methods=["DELETE"])
@api_permission_required(SITE_EDIT)
def delete_post_template(template_id):
    """Delete a template; the articles made from it stay as they are.

    Args:
        template_id: Template ID.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If the template does not exist.
    """
    post_template_service.delete(template_id)
    return "", 204


@site_bp.route("/post-templates/<int:template_id>/filled/", methods=["GET"])
@api_permission_required(SITE_EDIT)
def fill_post_template(template_id):
    """Fill a template for a month; nothing is saved.

    Query parameters:
        month: The month the article is about, ``YYYY-MM`` (required).

    Args:
        template_id: Template ID.

    Returns:
        JSON of the fields an article starts with.

    Raises:
        NotFoundError: If the template does not exist.
        ValidationError: If the month is missing or invalid.
    """
    try:
        month = datetime.strptime(text_arg("month") or "", "%Y-%m").date()
    except ValueError as e:
        raise ValidationError("A month is YYYY-MM.", field="month") from e
    return jsonify(post_template_service.fill(template_id, month))


# ---------------------------------------------------------------------------
# Redirections
# ---------------------------------------------------------------------------


@site_bp.route("/redirects/", methods=["GET"])
@api_permission_required(SITE_EDIT)
def list_redirects():
    """List the redirections of old public URLs, paginated.

    Query parameters:
        page, per_page: Pagination.
        search: Matched against the source and the target.

    Returns:
        Paginated JSON envelope of redirections.
    """
    page, per_page = parse_pagination_args()
    pagination = content_service.list_redirects_paginated(
        page=page, per_page=per_page, search=search_arg()
    )
    return paginated_response(
        [_redirect_dict(r) for r in pagination.items], pagination.total, page, per_page
    )


@site_bp.route("/redirects/", methods=["POST"])
@api_permission_required(SITE_PUBLISH)
def create_redirect():
    """Redirect an old public path to a path or URL.

    Returns:
        Tuple of (JSON redirection, 201).

    Raises:
        ValidationError: If a path is malformed, the source already redirects
            (``TAKEN``), the code is unsupported or it loops onto itself.
    """
    body = load_json_body(redirect_schema)
    item = content_service.create_redirect(
        body["source_path"], body["target_url"], body["status_code"]
    )
    return jsonify(_redirect_dict(item)), 201


@site_bp.route("/redirects/<int:redirect_id>/", methods=["DELETE"])
@api_permission_required(SITE_PUBLISH)
def delete_redirect(redirect_id):
    """Delete a redirection.

    Args:
        redirect_id: Redirect ID.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If the redirection does not exist.
    """
    content_service.delete_redirect(redirect_id)
    return "", 204
