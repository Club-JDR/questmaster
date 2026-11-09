"""Public site routes: home page, news articles, health check."""

from flask import Blueprint, render_template

from core.exceptions import NotFoundError
from core.services import ContentService, ShowcaseService

site_bp = Blueprint("site", __name__)

content_service = ContentService()
showcase_service = ShowcaseService()

HOME_GAMES_LIMIT = 4
HOME_POSTS_LIMIT = 3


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


@site_bp.route("/healthz", methods=["GET"])
def health():
    """Liveness probe for Docker and the reverse proxy (no database access)."""
    return {"status": "ok"}


@site_bp.app_errorhandler(NotFoundError)
@site_bp.app_errorhandler(404)
def not_found(_error):
    """Render the French 404 page for unknown URLs and missing content."""
    return render_template("404.j2"), 404


@site_bp.app_errorhandler(500)
def server_error(_error):
    """Render the French error page for unexpected failures."""
    return render_template("500.j2"), 500
