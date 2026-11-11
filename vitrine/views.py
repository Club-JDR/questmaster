"""Public site routes: home, news, editable pages, previews, SEO files, media."""

import logging

from flask import (
    Blueprint,
    Response,
    current_app,
    redirect,
    render_template,
    request,
    send_from_directory,
)
from sqlalchemy.exc import SQLAlchemyError

from config.constants import CONTENT_KIND_PAGE
from core.exceptions import NotFoundError
from core.services import ContentService, ShowcaseService
from core.utils.preview import read_preview_token

logger = logging.getLogger(__name__)

site_bp = Blueprint("site", __name__)

content_service = ContentService()
showcase_service = ShowcaseService()

HOME_GAMES_LIMIT = 4
HOME_POSTS_LIMIT = 3
MEDIA_MAX_AGE = 365 * 24 * 3600  # media files are immutable (UUID names)
SERVED_MEDIA_SUFFIXES = (".webp", ".pdf")


@site_bp.app_context_processor
def inject_menu():
    """Expose the editable pages listed in the navigation (cached).

    Never fails: error pages must render even when the database is down.
    """
    try:
        return {"menu_pages": content_service.get_menu()}
    except SQLAlchemyError:
        logger.exception("Could not load the site menu")
        return {"menu_pages": []}


@site_bp.app_context_processor
def inject_discord_url():
    """Expose the Discord server link (cached invite from the server widget).

    Never fails: ``discord_url`` is None when unavailable and the Discord
    links are then hidden.
    """
    try:
        return {"discord_url": showcase_service.get_discord_url()}
    except SQLAlchemyError:
        logger.exception("Could not resolve the Discord link")
        return {"discord_url": None}


@site_bp.route("/", methods=["GET"])
def home():
    """Render the home page: hero, upcoming games, news, club, membership."""
    return render_template(
        "home.j2",
        figures=showcase_service.get_key_figures(),
        games=showcase_service.list_upcoming_games(HOME_GAMES_LIMIT),
        posts=content_service.list_recent_posts(HOME_POSTS_LIMIT),
    )


@site_bp.route("/actualites/", methods=["GET"])
def list_posts():
    """Render the list of published news articles."""
    return render_template("posts.j2", posts=content_service.list_published_posts())


@site_bp.route("/actualites/<slug>/", methods=["GET"])
def show_post(slug: str):
    """Render one published news article.

    Args:
        slug: URL slug of the article.
    """
    post = content_service.get_published_post(slug)
    return render_template("post.j2", post=post, related=content_service.list_related_posts(post))


@site_bp.route("/<slug>/", methods=["GET"])
@site_bp.route("/<parent_slug>/<slug>/", methods=["GET"])
def show_page(slug: str, parent_slug: str | None = None):
    """Render a published editable page (``/faq/``, or ``/jeux/dnd/`` for a sub-page).

    Args:
        slug: URL slug of the page.
        parent_slug: Slug of its parent page, for a sub-page.
    """
    page = content_service.get_published_page(slug, parent_slug)
    return render_template(
        "page.j2", page=page, subpages=content_service.list_published_subpages(page)
    )


@site_bp.route("/apercu/<token>/", methods=["GET"])
def preview(token: str):
    """Render a page or post whatever its status, from a signed admin link.

    Args:
        token: Signed, expiring token built by the QuestMaster admin.
    """
    granted = read_preview_token(token, current_app.config["SITE_PREVIEW_SECRET"])
    if granted is None:
        raise NotFoundError("Invalid or expired preview link", resource_type="preview")
    kind, content_id = granted
    content = content_service.get_preview(kind, content_id)
    if kind == CONTENT_KIND_PAGE:
        html = render_template(
            "page.j2",
            page=content,
            subpages=content_service.list_published_subpages(content),
            apercu=True,
        )
    else:
        html = render_template(
            "post.j2",
            post=content,
            related=content_service.list_related_posts(content),
            apercu=True,
        )
    response = Response(html)
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Cache-Control"] = "no-store"
    return response


@site_bp.route("/sitemap.xml", methods=["GET"])
def sitemap():
    """Serve the XML sitemap of indexable public content."""
    xml = render_template("sitemap.xml.j2", entries=content_service.get_sitemap_entries())
    return Response(xml, mimetype="application/xml")


@site_bp.route("/robots.txt", methods=["GET"])
def robots():
    """Serve robots.txt, pointing crawlers to the sitemap."""
    site_url = current_app.config["SITE_BASE_URL"]
    body = f"User-agent: *\nAllow: /\nDisallow: /apercu/\n\nSitemap: {site_url}/sitemap.xml\n"
    return Response(body, mimetype="text/plain")


@site_bp.route("/media/<path:filename>", methods=["GET"])
def media_file(filename: str):
    """Serve a media library file (fallback when the reverse proxy does not).

    Only the converted WebP images and PDF documents written by the admin
    are served; PDFs are downloaded rather than displayed.

    Args:
        filename: Storage path relative to ``MEDIA_ROOT``.
    """
    if not filename.endswith(SERVED_MEDIA_SUFFIXES):
        raise NotFoundError("Unknown media", resource_type="media")
    response = send_from_directory(
        current_app.config["MEDIA_ROOT"],
        filename,
        max_age=MEDIA_MAX_AGE,
        as_attachment=filename.endswith(".pdf"),
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = f"public, max-age={MEDIA_MAX_AGE}, immutable"
    return response


@site_bp.route("/healthz", methods=["GET"])
def health():
    """Liveness probe for Docker and the reverse proxy (no database access)."""
    return {"status": "ok"}


@site_bp.app_errorhandler(NotFoundError)
@site_bp.app_errorhandler(404)
def not_found(_error):
    """Redirect moved URLs, or render the French 404 page."""
    if request.method in ("GET", "HEAD"):
        target = content_service.find_redirect(request.path)
        if target is not None:
            target_url, status_code = target
            return redirect(target_url, code=status_code)
    return render_template("404.j2"), 404


@site_bp.app_errorhandler(500)
def server_error(_error):
    """Render the French error page for unexpected failures."""
    return render_template("500.j2"), 500
