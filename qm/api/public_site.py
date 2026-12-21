"""Public site content (club-jdr.fr): anonymous, read-only.

What the Nuxt site (``front/vitrine/``) renders, over
``ContentService`` (pages, news, navigation, redirections, sitemap, previews),
``ShowcaseService`` (the home page's QuestMaster figures and games) and
``RulesService`` (the club's rules, also on QuestMaster). No
authentication: only published content is answered, except through a signed,
expiring preview token built by the admin (``core.utils.preview``).

Markdown reaches the site pre-rendered and sanitized (``*_html`` fields), never
parsed client-side. Media come with absolute URLs (``MEDIA_BASE_URL``).

The admin CMS lives under ``/site/`` (``qm.api.site``); these reads are under
``/public/``.
"""

from flask import Blueprint, current_app, jsonify, request

from config.constants import CONTENT_KIND_PAGE, CONTENT_STATUS_PUBLISHED, RULES_PATHS
from core.exceptions import NotFoundError, ValidationError
from core.models import Game, GameSession, Media, Page, Post
from core.services import ContentService, ShowcaseService
from core.services.content import post_path
from core.services.home_content import HOME_PILLARS, HomeContentService
from core.services.membership import MembershipService
from core.utils.media import media_srcset, media_url
from core.utils.preview import read_preview_token
from core.web.markdown import (
    content_summary,
    render_content_markdown,
    render_content_with_toc,
    render_title,
)
from qm.api.pagination import paginated_response
from qm.api.rules import rules_page_json, rules_service

public_site_bp = Blueprint("api_public_site", __name__, url_prefix="/public")

content_service = ContentService()
showcase_service = ShowcaseService()
membership_service = MembershipService()
home_content_service = HomeContentService()

HOME_GAMES_LIMIT = 5
HOME_SESSIONS_LIMIT = 8
HOME_POSTS_LIMIT = 5
SUMMARY_LENGTH = 160
LARGE_IMAGE_WIDTH = 1280
CARD_IMAGE_WIDTH = 640
MAX_REDIRECT_PATH_LENGTH = 2048


# ---------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------


def _media_json(media: Media | None) -> dict | None:
    """Serialise an image for ``<img>`` (the ``SiteImage`` schema).

    Args:
        media: Media image, or None.

    Returns:
        ``src`` (large variant), ``src_card`` (card variant), ``srcset``,
        ``width``, ``height`` and ``alt`` (empty for a decorative image), or
        None without an image.
    """
    if media is None:
        return None
    return {
        "src": media_url(media, LARGE_IMAGE_WIDTH),
        "src_card": media_url(media, CARD_IMAGE_WIDTH),
        "srcset": media_srcset(media),
        "width": media.width,
        "height": media.height,
        "alt": "" if media.is_decorative else (media.alt_text or ""),
    }


def _seo_json(content: Page | Post) -> dict:
    """Serialise the SEO fields a page head needs.

    Args:
        content: Page or Post.

    Returns:
        ``title`` (SEO title, else the title), ``description`` (may be None),
        ``noindex`` and ``image`` (sharing image, may be None).
    """
    return {
        "title": content.seo_title or content.title,
        "description": content.meta_description,
        "noindex": content.noindex,
        "image": _media_json(content.og_image),
    }


def _post_summary(post: Post) -> dict:
    """Serialise a news article for a list (the ``SitePostSummary`` schema)."""
    return {
        "slug": post.slug,
        "path": post_path(post.slug),
        "title": post.title,
        "excerpt": post.excerpt,
        "published_at": post.published_at.isoformat() if post.published_at else None,
    }


def _post_json(post: Post) -> dict:
    """Serialise a news article with its rendered body (the ``SitePost`` schema)."""
    seo = _seo_json(post)
    # Sharing falls back to the cover; the description to the excerpt, then the title.
    seo["image"] = seo["image"] or _media_json(post.cover)
    seo["description"] = seo["description"] or post.excerpt or post.title
    return {
        **_post_summary(post),
        "updated_at": post.updated_at.isoformat() if post.updated_at else None,
        "author": post.author.name if post.author else None,
        "cover": _media_json(post.cover),
        "body_html": str(render_content_markdown(post.body_md)),
        "seo": seo,
        "related": [_post_summary(other) for other in content_service.list_related_posts(post)],
    }


def _subpage_json(page: Page) -> dict:
    """Serialise a sub-page card: its description, or the start of its text."""
    return {
        "path": page.path,
        "title": page.title,
        "summary": page.meta_description or content_summary(page.body_md, SUMMARY_LENGTH),
        "image": _media_json(page.og_image),
    }


def _page_json(page: Page) -> dict:
    """Serialise a page with its rendered body and sub-pages (the ``SitePage`` schema).

    A page whose body is empty only groups its sub-pages: ``body_html`` is then
    empty and the site shows the sub-page cards in its place. A parent that is not
    published is left out: its title is not public and its address is a 404.
    """
    has_body = bool(page.body_md and page.body_md.strip())
    body_html, toc = render_content_with_toc(page.body_md) if has_body else ("", [])
    parent = page.parent
    if parent is not None and parent.status != CONTENT_STATUS_PUBLISHED:
        parent = None
    return {
        "path": page.path,
        "title": page.title,
        "parent": {"path": parent.path, "title": parent.title} if parent else None,
        "body_html": str(body_html),
        "toc": toc,
        "seo": _seo_json(page),
        "subpages": [_subpage_json(sub) for sub in content_service.list_published_subpages(page)],
    }


def _game_json(game: Game) -> dict:
    """Serialise an open game for the home page (the ``PublicGame`` schema)."""
    return {
        "slug": game.slug,
        "name": game.name,
        "type": game.type,
        "date": game.date.isoformat(),
        "img": game.img or None,
        "system": game.system.name,
        "gm": game.gm.name,
        "party_size": game.party_size,
        "player_count": len(game.players),
        "party_selection": game.party_selection,
    }


def _home_texts_json(home: dict[str, str | None]) -> dict:
    """Serialise the home page's texts, rendered (the ``PublicHomeTexts`` schema)."""

    def html(name: str) -> str:
        return str(render_content_markdown(home[name]))

    return {
        "hero_label": home["hero_label"],
        "hero_title_html": str(render_title(home["hero_title"])),
        "hero_html": html("hero_text"),
        "club_title": home["club_title"],
        "club_html": html("club_text"),
        "pillars": [
            {"title": home[f"pillar_{n}_title"], "html": html(f"pillar_{n}_text")}
            for n in range(1, HOME_PILLARS + 1)
        ],
        "questmaster_title": home["questmaster_title"],
        "questmaster_html": html("questmaster_text"),
        "signup_note_html": html("signup_note"),
        "association_title": home["association_title"],
        "association_html": html("association_text"),
        "donation_url": home["donation_url"],
    }


def _session_json(session: GameSession) -> dict:
    """Serialise a game's next session for the home page (the ``PublicSession`` schema)."""
    game = session.game
    return {
        "slug": game.slug,
        "name": game.name,
        "type": game.type,
        "status": game.status,
        "start": session.start.isoformat(),
        "img": game.img or None,
        "system": game.system.name,
        "gm": game.gm.name,
        "party_size": game.party_size,
        "player_count": len(game.players),
        "party_selection": game.party_selection,
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@public_site_bp.route("/layout/", methods=["GET"])
def get_layout():
    """Get what every page frames its content with.

    Returns:
        JSON with ``menu`` (pages listed in the navigation, each with its
        ``children``), ``discord_url`` (invite link, or None when invalid),
        ``questmaster_url``, ``donation_url`` (the donation form, or None when
        not configured) and ``membership``: the season open to joining
        (``season``, ``label``, ``price_cents``, ``text_html``: the home page's
        « Adhérez » text, ``join_url``), or None.
    """
    questmaster_url = current_app.config["QUESTMASTER_BASE_URL"].rstrip("/")
    tier = membership_service.current_offer()
    membership = (
        {
            "season": tier.season,
            "label": tier.label,
            "price_cents": tier.price_cents,
            "text_html": str(render_content_markdown(membership_service.site_text(tier))),
            "join_url": f"{questmaster_url}/adherer/",
        }
        if tier
        else None
    )
    return jsonify(
        {
            "menu": content_service.get_menu(),
            "discord_url": showcase_service.get_discord_url(),
            "questmaster_url": questmaster_url,
            "donation_url": home_content_service.get_donation_url(),
            "membership": membership,
        }
    )


@public_site_bp.route("/cache-version/", methods=["GET"])
def get_cache_version():
    """Get the version of the site's cached pages, which the site checks every few seconds.

    A content edit, a membership tier change or the admin cache panel changes it:
    the site then empties its page cache.

    Returns:
        JSON with ``version``, an opaque token.
    """
    response = jsonify({"version": showcase_service.get_pages_version()})
    response.headers["Cache-Control"] = "no-store"
    return response


def _home_json(home: dict[str, str | None]) -> dict:
    """Serialise the home page with given texts (the ``PublicHome`` schema)."""
    return {
        "texts": _home_texts_json(home),
        "figures": showcase_service.get_key_figures(),
        "events": showcase_service.list_running_events(),
        "games": [_game_json(g) for g in showcase_service.list_upcoming_games(HOME_GAMES_LIMIT)],
        "sessions": [
            _session_json(s) for s in showcase_service.list_upcoming_sessions(HOME_SESSIONS_LIMIT)
        ],
        "posts": [_post_summary(p) for p in content_service.list_recent_posts(HOME_POSTS_LIMIT)],
    }


@public_site_bp.route("/home/", methods=["GET"])
def get_home():
    """Get the home page's texts, figures, events, open games, next sessions and latest news.

    Returns:
        JSON with ``texts`` (written in the admin, rendered), ``figures``
        (``players`` and ``gms`` may be None when Discord is unreachable),
        ``events`` (the special events running), ``games`` (open for
        registration), ``sessions`` (each game's next session, one per game) and
        ``posts``.
    """
    return jsonify(_home_json(home_content_service.get()))


@public_site_bp.route("/home/preview/<token>/", methods=["GET"])
def get_home_preview(token: str):
    """Get the home page with the unsaved texts of an admin's preview.

    Args:
        token: Token of the preview link, valid for an hour.

    Returns:
        JSON as for the home page, served ``no-store``.

    Raises:
        NotFoundError: If the preview is unknown or expired (404).
    """
    response = jsonify(_home_json(home_content_service.get_preview(token)))
    response.headers["Cache-Control"] = "no-store"
    return response


@public_site_bp.route("/posts/", methods=["GET"])
def list_posts():
    """List the published news articles, newest first, ``SITE_POSTS_PER_PAGE`` a page.

    Query parameters:
        page: Page number (1-based; anything else reads as 1).

    Returns:
        Paginated JSON of article summaries.

    Raises:
        NotFoundError: If the page is past the last one (404).
    """
    page = max(1, request.args.get("page", 1, type=int))
    result = content_service.list_published_posts(page)
    items = [_post_summary(p) for p in result.items]
    return paginated_response(items, result.total, result.page, result.per_page)


@public_site_bp.route("/posts/<slug>/", methods=["GET"])
def get_post(slug: str):
    """Get a published news article.

    Args:
        slug: Article slug.

    Returns:
        JSON article with its rendered body and related articles.

    Raises:
        NotFoundError: If no visible article has this slug (404).
    """
    return jsonify(_post_json(content_service.get_published_post(slug)))


@public_site_bp.route("/pages/<slug>/", methods=["GET"])
@public_site_bp.route("/pages/<parent_slug>/<slug>/", methods=["GET"])
def get_page(slug: str, parent_slug: str | None = None):
    """Get a published page (``/faq/``, or ``/jeux/dnd/`` for a sub-page).

    Args:
        slug: Page slug.
        parent_slug: Slug of its parent page, for a sub-page.

    Returns:
        JSON page with its rendered body, table of contents and sub-pages.

    Raises:
        NotFoundError: If no published page has this path (404).
    """
    return jsonify(_page_json(content_service.get_published_page(slug, parent_slug)))


@public_site_bp.route("/preview/<token>/", methods=["GET"])
def get_preview(token: str):
    """Get a page or an article whatever its status, from a signed admin link.

    Args:
        token: Signed, expiring token built by the QuestMaster admin.

    Returns:
        JSON with ``kind`` (``page`` or ``post``) and the content under that
        key, served ``no-store``.

    Raises:
        NotFoundError: If the token is forged or expired, or the content is
            gone (404).
    """
    granted = read_preview_token(token, current_app.config["SITE_PREVIEW_SECRET"])
    if granted is None:
        raise NotFoundError("Invalid or expired preview link", resource_type="preview")
    kind, content_id = granted
    content = content_service.get_preview(kind, content_id)
    body = (
        {"kind": kind, "page": _page_json(content)}
        if kind == CONTENT_KIND_PAGE
        else {"kind": kind, "post": _post_json(content)}
    )
    response = jsonify(body)
    response.headers["Cache-Control"] = "no-store"
    return response


@public_site_bp.route("/redirect/", methods=["GET"])
def find_redirect():
    """Find where a moved public URL now lives (the site asks on a 404).

    Query parameters:
        path: The requested site path (``/old-page/``); tried with and
            without its trailing slash.

    Returns:
        JSON with ``target_url`` and ``status_code`` (301, 302…); the serving is
        counted in the redirection's ``hits``.

    Raises:
        ValidationError: If ``path`` is missing, relative or too long (400).
        NotFoundError: If no redirection matches (404).
    """
    path = request.args.get("path", "")
    if not path.startswith("/") or len(path) > MAX_REDIRECT_PATH_LENGTH:
        raise ValidationError("path must be an absolute site path", field="path")
    target = content_service.serve_redirect(path)
    if target is None:
        raise NotFoundError("No redirection for this path", resource_type="redirect")
    target_url, status_code = target
    return jsonify({"target_url": target_url, "status_code": status_code})


@public_site_bp.route("/rules/<document>/", methods=["GET"])
def get_rules(document: str):
    """Get a document of the club's rules as its version in force has it.

    The same page as QuestMaster's ``/reglement/``, of which the site's is the reference
    (canonical); its commands link to their help on QuestMaster.

    Args:
        document: ``general`` or ``gm``.

    Returns:
        JSON ``RulesPage``.

    Raises:
        NotFoundError: If the document is unknown or was never published.
    """
    questmaster_url = current_app.config["QUESTMASTER_BASE_URL"].rstrip("/")
    return jsonify(rules_page_json(document, questmaster_url))


@public_site_bp.route("/sitemap/", methods=["GET"])
def get_sitemap():
    """List the indexable published pages and articles, for ``sitemap.xml``.

    The rules published come first: their pages are the site's own.

    Returns:
        JSON with ``items`` (``path`` and ``lastmod`` as ``YYYY-MM-DD``).
    """
    rules = [
        {"path": RULES_PATHS[version.document], "lastmod": version.published_at.date().isoformat()}
        for version in rules_service.published_all()
    ]
    return jsonify({"items": rules + content_service.get_sitemap_entries()})
