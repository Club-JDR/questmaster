"""Admin routes for the public site's content: pages, news articles, redirections.

Content is written here, in QuestMaster, and rendered by the public site app
(``vitrine/``). Drafting needs ``site.edit``; publishing (or changing a
published content's status) also needs ``site.publish``.
"""

# Third-party imports
from flask import current_app, flash, redirect, render_template, request, session, url_for

# Local imports
from config.constants import (
    ADMIN_PAGE_SIZE,
    CONTENT_KIND_PAGE,
    CONTENT_KIND_POST,
    CONTENT_STATUS_DRAFT,
    CONTENT_STATUS_LABELS,
    CONTENT_STATUS_PUBLISHED,
    REDIRECT_STATUS_CODES,
)
from core.exceptions import NotFoundError, ValidationError
from core.models import Page, Post
from core.services.content import ContentService, post_path
from core.services.media import MediaService
from core.utils.preview import make_preview_token
from core.utils.timezone import parse_wall_clock_datetime, to_local
from qm.views.admin import admin_bp, get_list_params
from qm.views.auth import has_permission, require_permission

content_service = ContentService()
media_service = MediaService()

_FIELD_MESSAGES = {
    "title": "Le titre est obligatoire.",
    "slug": "Le slug (adresse) est invalide.",
    "status": "Statut inconnu.",
    "position": "La position dans le menu doit être un nombre entier.",
    "published_at": "La date de publication est invalide.",
    "seo_score": "Score SEO invalide.",
    "og_image_media_id": "L'image de partage doit être une image de la médiathèque.",
    "cover_media_id": "L'image de couverture doit être une image de la médiathèque.",
    "source_path": "L'ancienne adresse doit être un chemin du site (commençant par /).",
    "target_url": "La destination doit être un chemin (/…) ou une URL http(s), différente de la source.",
    "status_code": "Code de redirection non pris en charge.",
    "parent_id": "La page parente choisie n'existe pas.",
}
_CODE_MESSAGES = {
    "SLUG_TAKEN": "Ce slug est déjà utilisé par un autre contenu.",
    "SLUG_RESERVED": "Ce slug est réservé par le site (actualites, media, apercu…).",
    "TAKEN": "Une redirection existe déjà pour cette adresse.",
    "PARENT_NESTED": "Une sous-page ne peut pas être page parente : un seul niveau est possible.",
    "HAS_CHILDREN": "Cette page a des sous-pages : déplacez-les ou supprimez-les d'abord.",
}


def _flash_validation_error(error: ValidationError) -> None:
    """Flash a French message for a content validation failure.

    Args:
        error: The English domain exception raised by the service.
    """
    message = _CODE_MESSAGES.get(error.code) or _FIELD_MESSAGES.get(
        error.field, "Les informations saisies sont invalides."
    )
    flash(message, "danger")


def _can_publish() -> bool:
    """Whether the current user may publish or unpublish site content."""
    return has_permission("site.publish")


def _site_url(path: str) -> str:
    """Absolute public site URL of a path."""
    return f"{current_app.config['SITE_BASE_URL']}{path}"


def _preview_url(kind: str, content_id: int) -> str:
    """Signed, expiring public site URL previewing a content, drafts included."""
    token = make_preview_token(kind, content_id, current_app.config["SITE_PREVIEW_SECRET"])
    return _site_url(f"/apercu/{token}/")


def _common_form() -> dict:
    """Read the fields shared by the page and post forms."""
    form = request.form
    return {
        "title": form.get("title", ""),
        "slug": form.get("slug", ""),
        "body_md": form.get("body_md", ""),
        "status": form.get("status", CONTENT_STATUS_DRAFT),
        "seo_title": form.get("seo_title", ""),
        "meta_description": form.get("meta_description", ""),
        "focus_keyphrase": form.get("focus_keyphrase", ""),
        "noindex": form.get("noindex") == "on",
        "seo_score": form.get("seo_score", ""),
        "og_image_media_id": form.get("og_image_media_id", ""),
    }


def _warn_if_status_kept(requested: str | None, saved: Page | Post) -> None:
    """Tell an editor without the publish right that the status did not change.

    Args:
        requested: Status submitted in the form.
        saved: The saved page or post (its status was kept by the service).
    """
    if requested != saved.status:
        flash(
            "Seul·e un·e éditeur·rice autorisé·e peut changer le statut de publication.", "warning"
        )


_CONTENT_FIELDS = (
    "title",
    "slug",
    "body_md",
    "status",
    "seo_title",
    "meta_description",
    "focus_keyphrase",
    "og_image_media_id",
    "position",
    "menu_label",
    "parent_id",
    "excerpt",
    "cover_media_id",
)


def _content_values(content) -> dict:
    """Form values of a saved page or post (strings, as the form posts them)."""
    if content is None:
        return {"status": CONTENT_STATUS_DRAFT}
    values = {
        field: "" if getattr(content, field, None) is None else str(getattr(content, field))
        for field in _CONTENT_FIELDS
    }
    for flag in ("noindex", "show_in_menu"):
        if getattr(content, flag, False):
            values[flag] = "on"
    published_at = getattr(content, "published_at", None)
    if published_at is not None:
        values["published_at"] = to_local(published_at).strftime("%Y-%m-%dT%H:%M")
    return values


def _form_context(kind: str, content) -> dict:
    """Template variables shared by the page and post forms.

    After a failed submission the form is filled back with what was posted,
    so nothing typed is lost.
    """
    context = {
        "values": request.form if request.method == "POST" else _content_values(content),
        "kind": kind,
        "statuses": CONTENT_STATUS_LABELS,
        "can_publish": _can_publish(),
        "images": media_service.list_images(),
        "site_url": current_app.config["SITE_BASE_URL"],
        "preview_url": None,
        "public_url": None,
    }
    if content is not None:
        context["preview_url"] = _preview_url(kind, content.id)
        if content.status == CONTENT_STATUS_PUBLISHED:
            path = content.path if kind == CONTENT_KIND_PAGE else post_path(content.slug)
            context["public_url"] = _site_url(path)
    return context


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------


def _page_form() -> dict:
    """Read the page form."""
    data = _common_form()
    data.update(
        position=request.form.get("position", "0"),
        show_in_menu=request.form.get("show_in_menu") == "on",
        menu_label=request.form.get("menu_label", ""),
        parent_id=request.form.get("parent_id", ""),
    )
    return data


@admin_bp.route("/site/pages/", methods=["GET"])
@require_permission("site.edit")
def list_pages():
    """List the public site's pages with search and pagination."""
    page, search = get_list_params()
    pagination = content_service.list_pages_paginated(
        page=page, per_page=ADMIN_PAGE_SIZE, search=search
    )
    return render_template(
        "admin/site/pages_list.html",
        pagination=pagination,
        search=search,
        statuses=CONTENT_STATUS_LABELS,
    )


@admin_bp.route("/site/pages/new", methods=["GET", "POST"])
@require_permission("site.edit")
def create_page():
    """Create a page of the public site."""
    if request.method == "POST":
        data = _page_form()
        try:
            page = content_service.create_page(data, session.get("user_id"), _can_publish())
            _warn_if_status_kept(data["status"], page)
            flash("Page créée.", "success")
            return redirect(url_for("admin.edit_page", page_id=page.id))
        except ValidationError as e:
            _flash_validation_error(e)
    return render_template(
        "admin/site/content_form.html",
        content=None,
        parents=content_service.list_parent_choices(None),
        **_form_context(CONTENT_KIND_PAGE, None),
    )


@admin_bp.route("/site/pages/<int:page_id>/edit", methods=["GET", "POST"])
@require_permission("site.edit")
def edit_page(page_id: int):
    """Edit a page of the public site.

    Args:
        page_id: Page ID.
    """
    try:
        page = content_service.get_page(page_id)
    except NotFoundError:
        flash("Page introuvable.", "danger")
        return redirect(url_for("admin.list_pages"))

    if request.method == "POST":
        data = _page_form()
        try:
            page = content_service.update_page(
                page_id, data, session.get("user_id"), _can_publish()
            )
            _warn_if_status_kept(data["status"], page)
            flash("Page enregistrée.", "success")
            return redirect(url_for("admin.edit_page", page_id=page_id))
        except ValidationError as e:
            _flash_validation_error(e)
    return render_template(
        "admin/site/content_form.html",
        content=page,
        parents=content_service.list_parent_choices(page),
        **_form_context(CONTENT_KIND_PAGE, page),
    )


@admin_bp.route("/site/pages/<int:page_id>/delete", methods=["POST"])
@require_permission("site.publish")
def delete_page(page_id: int):
    """Delete a page of the public site.

    Args:
        page_id: Page ID.
    """
    try:
        content_service.delete_page(page_id)
        flash("Page supprimée.", "success")
    except NotFoundError:
        flash("Page introuvable.", "danger")
    except ValidationError as e:
        _flash_validation_error(e)
    return redirect(url_for("admin.list_pages"))


# ---------------------------------------------------------------------------
# Posts
# ---------------------------------------------------------------------------


def _post_form() -> dict:
    """Read the post form.

    Raises:
        ValidationError: If the publication date cannot be parsed.
    """
    data = _common_form()
    raw_date = request.form.get("published_at", "").strip()
    try:
        published_at = parse_wall_clock_datetime(raw_date) if raw_date else None
    except ValueError as e:
        raise ValidationError("Invalid publication date.", field="published_at") from e
    data.update(
        excerpt=request.form.get("excerpt", ""),
        published_at=published_at,
        cover_media_id=request.form.get("cover_media_id", ""),
    )
    return data


@admin_bp.route("/site/posts/", methods=["GET"])
@require_permission("site.edit")
def list_posts():
    """List the public site's news articles with search and pagination."""
    page, search = get_list_params()
    pagination = content_service.list_posts_paginated(
        page=page, per_page=ADMIN_PAGE_SIZE, search=search
    )
    return render_template(
        "admin/site/posts_list.html",
        pagination=pagination,
        search=search,
        statuses=CONTENT_STATUS_LABELS,
    )


@admin_bp.route("/site/posts/new", methods=["GET", "POST"])
@require_permission("site.edit")
def create_post():
    """Create a news article."""
    if request.method == "POST":
        try:
            data = _post_form()
            post = content_service.create_post(data, session.get("user_id"), _can_publish())
            _warn_if_status_kept(data["status"], post)
            flash("Actualité créée.", "success")
            return redirect(url_for("admin.edit_post", post_id=post.id))
        except ValidationError as e:
            _flash_validation_error(e)
    return render_template(
        "admin/site/content_form.html", content=None, **_form_context(CONTENT_KIND_POST, None)
    )


@admin_bp.route("/site/posts/<int:post_id>/edit", methods=["GET", "POST"])
@require_permission("site.edit")
def edit_post(post_id: int):
    """Edit a news article.

    Args:
        post_id: Post ID.
    """
    try:
        post = content_service.get_post(post_id)
    except NotFoundError:
        flash("Actualité introuvable.", "danger")
        return redirect(url_for("admin.list_posts"))

    if request.method == "POST":
        try:
            data = _post_form()
            post = content_service.update_post(
                post_id, data, session.get("user_id"), _can_publish()
            )
            _warn_if_status_kept(data["status"], post)
            flash("Actualité enregistrée.", "success")
            return redirect(url_for("admin.edit_post", post_id=post_id))
        except ValidationError as e:
            _flash_validation_error(e)
    return render_template(
        "admin/site/content_form.html", content=post, **_form_context(CONTENT_KIND_POST, post)
    )


@admin_bp.route("/site/posts/<int:post_id>/delete", methods=["POST"])
@require_permission("site.publish")
def delete_post(post_id: int):
    """Delete a news article.

    Args:
        post_id: Post ID.
    """
    try:
        content_service.delete_post(post_id)
        flash("Actualité supprimée.", "success")
    except NotFoundError:
        flash("Actualité introuvable.", "danger")
    return redirect(url_for("admin.list_posts"))


# ---------------------------------------------------------------------------
# Redirections
# ---------------------------------------------------------------------------


@admin_bp.route("/site/redirects/", methods=["GET", "POST"])
@require_permission("site.edit")
def list_redirects():
    """List redirections and create new ones (same page)."""
    if request.method == "POST":
        try:
            status_code = int(request.form.get("status_code", "301"))
        except ValueError:
            status_code = 0
        try:
            content_service.create_redirect(
                request.form.get("source_path", ""),
                request.form.get("target_url", ""),
                status_code,
            )
            flash("Redirection créée.", "success")
            return redirect(url_for("admin.list_redirects"))
        except ValidationError as e:
            _flash_validation_error(e)
    page, search = get_list_params()
    pagination = content_service.list_redirects_paginated(
        page=page, per_page=ADMIN_PAGE_SIZE, search=search
    )
    return render_template(
        "admin/site/redirects_list.html",
        pagination=pagination,
        search=search,
        status_codes=REDIRECT_STATUS_CODES,
        form=request.form,
    )


@admin_bp.route("/site/redirects/<int:redirect_id>/delete", methods=["POST"])
@require_permission("site.edit")
def delete_redirect(redirect_id: int):
    """Delete a redirection.

    Args:
        redirect_id: Redirect ID.
    """
    try:
        content_service.delete_redirect(redirect_id)
        flash("Redirection supprimée.", "success")
    except NotFoundError:
        flash("Redirection introuvable.", "danger")
    return redirect(url_for("admin.list_redirects"))
