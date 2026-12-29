"""Content service: public site pages, news articles and redirections.

The QuestMaster admin writes content through this service; the public site
(Nuxt, ``front/vitrine/``) reads it through the anonymous ``/api/v1/public/``.
Navigation, sitemap and redirections are cached in Redis and invalidated on
every write, which also has the site drop its cached pages.
"""

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlsplit

from slugify import slugify

from config.constants import (
    CONTENT_KIND_PAGE,
    CONTENT_KIND_POST,
    CONTENT_SLUG_MAX_LENGTH,
    CONTENT_STATUS_DRAFT,
    CONTENT_STATUS_PUBLISHED,
    CONTENT_STATUSES,
    REDIRECT_STATUS_CODES,
    SITE_POSTS_PER_PAGE,
    SITE_RESERVED_SLUGS,
)
from config.settings import Settings
from core.exceptions import NotFoundError, UnauthorizedError, ValidationError
from core.extensions import cache, db
from core.models import Page, Post, Redirect
from core.permissions import SITE_PUBLISH
from core.repositories.base import Pagination
from core.repositories.list_filters import ContentFilters
from core.repositories.page import PageRepository
from core.repositories.post import PostRepository
from core.repositories.redirect import RedirectRepository
from core.services.media import MediaService
from core.services.post_announcement import PostAnnouncementService
from core.services.redirect_hits import RedirectHitService
from core.services.showcase import ShowcaseService
from core.utils.logger import sanitize_log_value
from core.utils.timezone import now_utc
from core.utils.url import post_path

logger = logging.getLogger(__name__)

MENU_CACHE_KEY = "content:menu"
SITEMAP_CACHE_KEY = "content:sitemap"
REDIRECTS_CACHE_KEY = "content:redirects"
CONTENT_CACHE_KEYS = (MENU_CACHE_KEY, SITEMAP_CACHE_KEY, REDIRECTS_CACHE_KEY)
CONTENT_CACHE_TIMEOUT = 3600  # 1 hour; writes invalidate it immediately

SEO_SCORE_RANGE = (0, 100)


def page_path(slug: str, parent_slug: str | None = None) -> str:
    """Public path of a page.

    Args:
        slug: Page slug.
        parent_slug: Slug of the parent page, if any.

    Returns:
        Site-relative path (``/<slug>/`` or ``/<parent_slug>/<slug>/``).
    """
    return f"/{parent_slug}/{slug}/" if parent_slug else f"/{slug}/"


def _redirect_key(url: str) -> str | None:
    """What a redirection matches on: a site path, whatever its trailing slash.

    Args:
        url: A path, or an absolute URL.

    Returns:
        The path without trailing slash, query or fragment; None for another site's URL.
    """
    try:
        parts = urlsplit(url)
    except ValueError:  # a malformed host is not this site
        return None
    if parts.netloc and parts.netloc.lower() != urlsplit(Settings.SITE_BASE_URL).netloc.lower():
        return None
    return parts.path.rstrip("/") or "/"


@dataclass(frozen=True)
class SeoDraft:
    """What the editor is typing, checked against the other contents.

    Attributes:
        kind: ``page`` or ``post``.
        content_id: The edited content, None when creating.
        title: Its title (the SEO title's fallback, and the slug's).
        slug: Its slug, None to derive it from the title.
        parent_id: A page's parent, None for a top-level page or a post.
        seo_title: Its SEO title, None to use the title.
        focus_keyphrase: Its focus keyphrase, if any.
    """

    kind: str
    content_id: int | None = None
    title: str = ""
    slug: str | None = None
    parent_id: int | None = None
    seo_title: str | None = None
    focus_keyphrase: str | None = None


@dataclass
class SeoDuplicates:
    """The other contents sharing what should be unique to one.

    Attributes:
        slug: Content at the same address (saving would be refused).
        seo_title: Content with the same title in search results.
        focus_keyphrase: Content targeting the same keyphrase (they compete).
    """

    slug: list[Page | Post] = field(default_factory=list)
    seo_title: list[Page | Post] = field(default_factory=list)
    focus_keyphrase: list[Page | Post] = field(default_factory=list)


def _comparable(text: str | None) -> str:
    """What two titles or keyphrases are compared on: no case, accent nor punctuation."""
    return slugify(text or "", separator=" ")


def _text(data: dict, key: str) -> str | None:
    """Return a stripped text field, or None when empty."""
    value = data.get(key)
    if value is None:
        return None
    value = str(value).strip()
    return value or None


class ContentService:
    """Business logic for the public site's editorial content."""

    def __init__(
        self,
        post_repository: PostRepository | None = None,
        page_repository: PageRepository | None = None,
        redirect_repository: RedirectRepository | None = None,
        media_service: MediaService | None = None,
    ):
        self.posts = post_repository or PostRepository()
        self.pages = page_repository or PageRepository()
        self.redirects = redirect_repository or RedirectRepository()
        self.media = media_service or MediaService()
        self.hits = RedirectHitService(self.redirects)
        self.announcements = PostAnnouncementService(self.posts)

    # ------------------------------------------------------------------
    # Cache
    # ------------------------------------------------------------------

    @staticmethod
    def _cached(key: str, compute):
        """Return a cached value, computing and storing it on a miss."""
        value = cache.get(key)
        if value is None:
            value = compute()
            cache.set(key, value, timeout=CONTENT_CACHE_TIMEOUT)
        return value

    @staticmethod
    def clear_cache() -> None:
        """Drop the public site's cached navigation, sitemap and redirections."""
        cache.delete_many(*CONTENT_CACHE_KEYS)

    def _commit(self) -> None:
        """Commit the transaction and invalidate the public site's cache and pages."""
        db.session.commit()
        self.clear_cache()
        ShowcaseService.purge_site_pages()

    # ------------------------------------------------------------------
    # Public read side (/api/v1/public/)
    # ------------------------------------------------------------------

    def list_recent_posts(self, limit: int = 3) -> list[Post]:
        """Return the latest publicly visible posts.

        Args:
            limit: Maximum number of posts to return.

        Returns:
            Published posts whose publication date is reached, newest first.
        """
        return self.posts.list_published(now_utc(), limit=limit)

    def list_published_posts(
        self, page: int = 1, per_page: int = SITE_POSTS_PER_PAGE
    ) -> Pagination:
        """Return one page of the publicly visible posts, newest first.

        Args:
            page: Page number (1-based).
            per_page: Posts per page.

        Returns:
            Pagination of the published posts whose publication date is reached.

        Raises:
            NotFoundError: If ``page`` is past the last one (page 1 always exists).
        """
        result = self.posts.paginate_published(now_utc(), page, per_page)
        if page > 1 and page > result.pages:
            raise NotFoundError(
                f"News page {page} not found", resource_type="post", resource_id=page
            )
        return result

    def get_published_post(self, slug: str) -> Post:
        """Return a publicly visible post by slug.

        Args:
            slug: URL slug of the post.

        Returns:
            The published post.

        Raises:
            NotFoundError: If no visible post has this slug (unknown, draft or
                scheduled in the future).
        """
        post = self.posts.get_published_by_slug(slug, now_utc())
        if post is None:
            raise NotFoundError(f"Post '{slug}' not found", resource_type="post", resource_id=slug)
        return post

    def list_related_posts(self, post: Post, limit: int = 2) -> list[Post]:
        """Return other recent posts to suggest after an article.

        Args:
            post: The post being read (excluded from the result).
            limit: Maximum number of posts to return.

        Returns:
            Other published posts, newest first.
        """
        return self.posts.list_published_except(post.id, now_utc(), limit)

    def get_published_page(self, slug: str, parent_slug: str | None = None) -> Page:
        """Return a published page by its URL segments.

        Args:
            slug: URL slug of the page.
            parent_slug: Slug of its parent page, or None for a top-level page.

        Returns:
            The published page.

        Raises:
            NotFoundError: If no published page matches this path.
        """
        page = self.pages.get_published_by_path(slug, parent_slug)
        if page is None:
            path = page_path(slug, parent_slug)
            raise NotFoundError(f"Page '{path}' not found", resource_type="page", resource_id=path)
        return page

    def list_published_subpages(self, page: Page) -> list[Page]:
        """Return the published sub-pages of a page (listed on the parent page).

        Args:
            page: The parent page.

        Returns:
            Published children, in menu order.
        """
        return self.pages.list_published_children(page.id)

    def get_menu(self) -> list[dict]:
        """Return the pages listed in the site navigation (cached).

        Top-level pages flagged for the menu, each with its published
        sub-pages flagged for the menu (shown as a sub-menu).

        Returns:
            ``{"path", "label", "children": [{"path", "label"}]}`` dicts, in
            menu order.
        """
        return self._cached(MENU_CACHE_KEY, self._build_menu)

    def _build_menu(self) -> list[dict]:
        """Build the navigation tree from the database."""
        return [
            {
                "path": page.path,
                "label": page.menu_label or page.title,
                "children": [
                    {"path": child.path, "label": child.menu_label or child.title}
                    for child in self.pages.list_published_children(page.id)
                    if child.show_in_menu
                ],
            }
            for page in self.pages.list_menu()
        ]

    def get_sitemap_entries(self) -> list[dict]:
        """Return the indexable public content for ``sitemap.xml`` (cached).

        Content flagged ``noindex`` is left out.

        Returns:
            ``{"path", "lastmod"}`` dicts (``lastmod`` as ``YYYY-MM-DD``).
        """
        return self._cached(SITEMAP_CACHE_KEY, self._build_sitemap_entries)

    def _build_sitemap_entries(self) -> list[dict]:
        """List indexable published pages and posts with their last change."""
        entries = [
            {"path": page.path, "lastmod": page.updated_at.date().isoformat()}
            for page in self.pages.list_published()
            if not page.noindex
        ]
        entries += [
            {"path": post_path(post.slug), "lastmod": post.updated_at.date().isoformat()}
            for post in self.posts.list_published(now_utc())
            if not post.noindex
        ]
        return entries

    def _get_redirect_map(self) -> dict[str, list]:
        """Return every redirection keyed by source path (cached)."""
        return self._cached(
            REDIRECTS_CACHE_KEY,
            lambda: {
                r.source_path: [r.target_url, r.status_code] for r in self.redirects.get_all()
            },
        )

    def find_redirect(self, path: str) -> tuple[str, int] | None:
        """Find where an unknown public path should redirect to.

        The path is tried as is, then with its trailing slash toggled, so
        ``/old`` and ``/old/`` both match.

        Args:
            path: Requested path (``request.path``).

        Returns:
            ``(target_url, status_code)``, or None if no redirection matches.
        """
        match = self._match_redirect(path)
        return match[1:] if match else None

    def serve_redirect(self, path: str) -> tuple[str, int] | None:
        """Find where an unknown public path redirects to, and count the serving.

        Same match as :meth:`find_redirect`; a match adds a hit to the
        redirection (counted in Redis, stored by the scheduler).

        Args:
            path: Requested path.

        Returns:
            ``(target_url, status_code)``, or None if no redirection matches.
        """
        match = self._match_redirect(path)
        if match is None:
            return None
        source, target, status_code = match
        self.hits.record(source)
        return target, status_code

    def _match_redirect(self, path: str) -> tuple[str, str, int] | None:
        """Return ``(source_path, target_url, status_code)`` of the matching redirection."""
        redirects = self._get_redirect_map()
        alternative = path[:-1] if path.endswith("/") and len(path) > 1 else f"{path}/"
        for candidate in (path, alternative):
            if candidate in redirects:
                target, status_code = redirects[candidate]
                return candidate, target, status_code
        return None

    def get_preview(self, kind: str, content_id: int) -> Page | Post:
        """Return a page or post whatever its status, for a signed preview.

        Args:
            kind: ``page`` or ``post``.
            content_id: ID of the content.

        Returns:
            The page or post.

        Raises:
            NotFoundError: If the kind is unknown or the content does not exist.
        """
        if kind == CONTENT_KIND_PAGE:
            return self.get_page(content_id)
        if kind == CONTENT_KIND_POST:
            return self.get_post(content_id)
        raise NotFoundError(f"Unknown content kind '{kind}'", resource_type=kind)

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _keep_status_unless_publisher(
        data: dict, current_status: str | None, can_publish: bool
    ) -> dict:
        """Ignore a status change requested by an editor who may not publish.

        Drafting (``site.edit``) never publishes, unpublishes or schedules:
        without the publish right, the content keeps its current status (a
        new one stays a draft). The caller compares the requested status with
        the saved one to tell the editor.

        Args:
            data: Raw field values.
            current_status: Status of the edited content, None when creating.
            can_publish: Whether the editor holds the publish right.

        Returns:
            The field values to validate (a copy when the status is forced).
        """
        if can_publish:
            return data
        return {**data, "status": current_status or CONTENT_STATUS_DRAFT}

    @staticmethod
    def _ensure_may_edit(content: Page | Post, can_publish: bool) -> None:
        """Refuse a change to content already online from an editor who may not publish.

        Drafting (``site.edit``) only ever changes drafts: what visitors read is
        changed by someone holding the publish right.

        Args:
            content: The saved page or post.
            can_publish: Whether the editor holds the publish right.

        Raises:
            UnauthorizedError: ``PUBLISH_REQUIRED`` for published content.
        """
        if content.status == CONTENT_STATUS_PUBLISHED and not can_publish:
            raise UnauthorizedError(
                "Changing published content needs the publish right.",
                action="edit_published_content",
                code="PUBLISH_REQUIRED",
                details={"permission": SITE_PUBLISH},
            )

    def _make_slug(self, raw: str | None, title: str) -> str:
        """Build a URL slug from the given slug, or from the title."""
        slug = slugify(raw or title, max_length=CONTENT_SLUG_MAX_LENGTH, word_boundary=True)
        if not slug:
            raise ValidationError("Slug cannot be empty.", field="slug")
        return slug

    def _check_media(self, media_id, field: str) -> int | None:
        """Validate an optional reference to an image of the media library."""
        return self.media.resolve_image(media_id, field=field)[0]

    def _clean_common(self, data: dict) -> dict:
        """Validate the fields shared by pages and posts (content + SEO).

        Args:
            data: Raw field values.

        Returns:
            Cleaned values, ready to set on the model.

        Raises:
            ValidationError: If the title is missing, the status unknown, the
                SEO score out of range or the sharing image invalid.
        """
        title = _text(data, "title")
        if not title:
            raise ValidationError("Title is required.", field="title")
        status = data.get("status") or CONTENT_STATUS_DRAFT
        if status not in CONTENT_STATUSES:
            raise ValidationError("Unknown status.", field="status", details={"value": status})
        seo_score = data.get("seo_score")
        if seo_score in (None, ""):
            seo_score = None
        else:
            try:
                seo_score = int(seo_score)
            except (TypeError, ValueError) as e:
                raise ValidationError("Invalid SEO score.", field="seo_score") from e
            low, high = SEO_SCORE_RANGE
            seo_score = max(low, min(high, seo_score))
        return {
            "title": title,
            "body_md": (data.get("body_md") or "").strip(),
            "status": status,
            "seo_title": _text(data, "seo_title"),
            "meta_description": _text(data, "meta_description"),
            "focus_keyphrase": _text(data, "focus_keyphrase"),
            "noindex": bool(data.get("noindex")),
            "seo_score": seo_score,
            # The analysis that gave the score ran in the editor, just before saving.
            "seo_checked_at": now_utc() if seo_score is not None else None,
            "og_image_media_id": self._check_media(
                data.get("og_image_media_id"), "og_image_media_id"
            ),
        }

    def _redirect_moved_content(self, old_path: str, new_path: str) -> None:
        """Keep the old URL of a renamed, published content working (301).

        Existing redirections to the old path are re-pointed to the new one
        (no chains), and a redirection *from* the new path is dropped, since it
        would otherwise shadow the content.

        Args:
            old_path: Previous public path.
            new_path: New public path.
        """
        if old_path == new_path:
            return
        shadowing = self.redirects.get_by_source(new_path)
        if shadowing is not None:
            self.redirects.delete(shadowing)
        for redirect in self.redirects.list_targeting(old_path):
            redirect.target_url = new_path
        existing = self.redirects.get_by_source(old_path)
        if existing is not None:
            existing.target_url = new_path
            existing.status_code = 301
        else:
            self.redirects.add(
                Redirect(source_path=old_path, target_url=new_path, status_code=301)
            )
        logger.info(f"Redirect added: {old_path} -> {new_path}")

    # ------------------------------------------------------------------
    # SEO checks (admin, while typing)
    # ------------------------------------------------------------------

    def find_seo_duplicates(self, draft: SeoDraft) -> SeoDuplicates:
        """Find the other contents sharing the edited one's address, SEO title or keyphrase.

        Titles and keyphrases are compared without case, accents nor punctuation;
        the address as the service would build it (slug from the title when blank).

        Args:
            draft: What the editor is typing.

        Returns:
            The other pages and posts, by what they share.

        Raises:
            ValidationError: If the kind is unknown.
        """
        if draft.kind not in (CONTENT_KIND_PAGE, CONTENT_KIND_POST):
            raise ValidationError("Unknown content kind.", field="kind")
        slug = slugify(
            draft.slug or draft.title, max_length=CONTENT_SLUG_MAX_LENGTH, word_boundary=True
        )
        title = _comparable(draft.seo_title or draft.title)
        keyphrase = _comparable(draft.focus_keyphrase)
        found = SeoDuplicates()
        for other in self._other_contents(draft):
            if slug and self._same_address(draft, slug, other):
                found.slug.append(other)
            if title and _comparable(other.seo_title or other.title) == title:
                found.seo_title.append(other)
            if keyphrase and _comparable(other.focus_keyphrase) == keyphrase:
                found.focus_keyphrase.append(other)
        return found

    def _other_contents(self, draft: SeoDraft) -> list[Page | Post]:
        """Every page and post but the edited one."""
        pages = [
            page
            for page in self.pages.list_seo_fields()
            if not (draft.kind == CONTENT_KIND_PAGE and page.id == draft.content_id)
        ]
        posts = [
            post
            for post in self.posts.list_seo_fields()
            if not (draft.kind == CONTENT_KIND_POST and post.id == draft.content_id)
        ]
        return [*pages, *posts]

    @staticmethod
    def _same_address(draft: SeoDraft, slug: str, other: Page | Post) -> bool:
        """Whether another content lives at the address the draft would take."""
        if draft.kind == CONTENT_KIND_POST:
            return isinstance(other, Post) and other.slug == slug
        return (
            isinstance(other, Page) and other.slug == slug and other.parent_id == draft.parent_id
        )

    # ------------------------------------------------------------------
    # Pages (admin)
    # ------------------------------------------------------------------

    def list_pages_paginated(
        self, page: int = 1, per_page: int = 25, filters: ContentFilters = ContentFilters()
    ) -> Pagination:
        """Get a filtered page of pages.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            filters: What to keep (see :class:`ContentFilters`).

        Returns:
            Pagination result of Page instances.
        """
        return self.pages.paginate_filtered(page=page, per_page=per_page, filters=filters)

    def list_parent_choices(self, page: Page | None = None) -> list[Page]:
        """Return the pages that can be chosen as a parent.

        Args:
            page: The edited page (excluded), None when creating.

        Returns:
            Top-level pages, in menu order; empty if ``page`` has sub-pages
            (it must then stay top-level).
        """
        if page is not None and page.children:
            return []
        return self.pages.list_top_level(exclude_id=page.id if page else None)

    def get_page(self, page_id: int) -> Page:
        """Get a page by ID, whatever its status.

        Args:
            page_id: Page ID.

        Returns:
            The page.

        Raises:
            NotFoundError: If the page does not exist.
        """
        page = self.pages.get_by_id(page_id)
        if page is None:
            raise NotFoundError(
                f"Page with id {page_id} not found", resource_type="page", resource_id=page_id
            )
        return page

    def _clean_parent(self, raw, page: Page | None) -> Page | None:
        """Validate the optional parent of a page (one level of nesting only).

        Args:
            raw: Parent page ID (int or numeric string), or None/empty.
            page: The edited page, None when creating.

        Returns:
            The parent page, or None for a top-level page.

        Raises:
            ValidationError: If the parent does not exist, is the page itself,
                is already a sub-page, or the page has sub-pages of its own.
        """
        if raw in (None, ""):
            return None
        try:
            parent = self.pages.get_by_id(int(raw))
        except (TypeError, ValueError) as e:
            raise ValidationError("Invalid parent page.", field="parent_id") from e
        if parent is None or (page is not None and parent.id == page.id):
            raise ValidationError("Invalid parent page.", field="parent_id")
        if parent.parent_id is not None:
            raise ValidationError(
                "A sub-page cannot be a parent.", field="parent_id", code="PARENT_NESTED"
            )
        if page is not None and page.children:
            raise ValidationError(
                "A page with sub-pages cannot have a parent.",
                field="parent_id",
                code="HAS_CHILDREN",
            )
        return parent

    def _clean_page(self, data: dict, page: Page | None) -> dict:
        """Validate page fields (common fields, parent, slug, menu)."""
        values = self._clean_common(data)
        parent = self._clean_parent(data.get("parent_id"), page)
        slug = self._make_slug(_text(data, "slug"), values["title"])
        if parent is None and slug in SITE_RESERVED_SLUGS:
            raise ValidationError("Slug is reserved.", field="slug", code="SLUG_RESERVED")
        other = self.pages.get_by_slug(slug, parent.id if parent else None)
        if other is not None and (page is None or other.id != page.id):
            raise ValidationError("Slug already used.", field="slug", code="SLUG_TAKEN")
        try:
            position = int(data.get("position") or 0)
        except (TypeError, ValueError) as e:
            raise ValidationError("Invalid position.", field="position") from e
        values.update(
            slug=slug,
            parent_id=parent.id if parent else None,
            position=position,
            show_in_menu=bool(data.get("show_in_menu")),
            menu_label=_text(data, "menu_label"),
        )
        return values

    def create_page(self, data: dict, editor_id: str | None, can_publish: bool = True) -> Page:
        """Create a page.

        Args:
            data: Field values (title, slug, body_md, status, menu and SEO fields).
            editor_id: Discord ID of the editor.
            can_publish: Whether the editor may set a status other than draft.

        Returns:
            The created page.

        Raises:
            ValidationError: If a field is invalid or the slug is taken/reserved.
        """
        data = self._keep_status_unless_publisher(data, None, can_publish)
        values = self._clean_page(data, None)
        page = Page(**values, updated_by_id=editor_id)
        self.pages.add(page)
        self._commit()
        logger.info(f"Page {page.id} created: {sanitize_log_value(page.slug)}")
        return page

    def update_page(
        self, page_id: int, data: dict, editor_id: str | None, can_publish: bool = True
    ) -> Page:
        """Update a page; moving a published page redirects its old URL.

        A page moves when its slug or its parent changes; renaming a parent
        also moves its published sub-pages, which get their own redirections.

        Args:
            page_id: Page ID.
            data: Field values (see :meth:`create_page`).
            editor_id: Discord ID of the editor.
            can_publish: Whether the editor may change the status.

        Returns:
            The updated page.

        Raises:
            ValidationError: If a field is invalid, the slug is taken/reserved
                or the parent is not allowed.
            UnauthorizedError: ``PUBLISH_REQUIRED``: the page is published and the
                editor may not publish.
        """
        page = self.get_page(page_id)
        self._ensure_may_edit(page, can_publish)
        data = self._keep_status_unless_publisher(data, page.status, can_publish)
        values = self._clean_page(data, page)
        new_parent = self.pages.get_by_id(values["parent_id"]) if values["parent_id"] else None
        new_path = page_path(values["slug"], new_parent.slug if new_parent else None)
        if page.status == CONTENT_STATUS_PUBLISHED:
            self._redirect_moved_content(page.path, new_path)
        for child in page.children:
            if child.status == CONTENT_STATUS_PUBLISHED:
                self._redirect_moved_content(child.path, page_path(child.slug, values["slug"]))
        for key, value in values.items():
            setattr(page, key, value)
        page.updated_by_id = editor_id
        self._commit()
        logger.info(f"Page {page_id} updated")
        return page

    def delete_page(self, page_id: int) -> None:
        """Delete a page without sub-pages.

        Args:
            page_id: Page ID.

        Raises:
            ValidationError: If the page still has sub-pages.
        """
        page = self.get_page(page_id)
        if page.children:
            raise ValidationError("Page has sub-pages.", field="page", code="HAS_CHILDREN")
        self.pages.delete(page)
        self._commit()
        logger.info(f"Page {page_id} deleted")

    # ------------------------------------------------------------------
    # Posts (admin)
    # ------------------------------------------------------------------

    def list_posts_paginated(
        self, page: int = 1, per_page: int = 25, filters: ContentFilters = ContentFilters()
    ) -> Pagination:
        """Get a filtered page of posts (all statuses).

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            filters: What to keep (see :class:`ContentFilters`).

        Returns:
            Pagination result of Post instances.
        """
        return self.posts.paginate_filtered(page=page, per_page=per_page, filters=filters)

    def get_post(self, post_id: int) -> Post:
        """Get a post by ID, whatever its status.

        Args:
            post_id: Post ID.

        Returns:
            The post.

        Raises:
            NotFoundError: If the post does not exist.
        """
        post = self.posts.get_by_id(post_id)
        if post is None:
            raise NotFoundError(
                f"Post with id {post_id} not found", resource_type="post", resource_id=post_id
            )
        return post

    def _clean_post(self, data: dict, post: Post | None, writer_id: str | None) -> dict:
        """Validate post fields (common fields, slug, excerpt, date, cover, announcement)."""
        values = self._clean_common(data)
        slug = self._make_slug(_text(data, "slug"), values["title"])
        other = self.posts.get_by_slug(slug)
        if other is not None and (post is None or other.id != post.id):
            raise ValidationError("Slug already used.", field="slug", code="SLUG_TAKEN")
        published_at = data.get("published_at")
        if published_at is not None and not isinstance(published_at, datetime):
            raise ValidationError("Invalid publication date.", field="published_at")
        if values["status"] == CONTENT_STATUS_PUBLISHED and published_at is None:
            published_at = now_utc()
        values.update(
            slug=slug,
            excerpt=_text(data, "excerpt"),
            published_at=published_at,
            cover_media_id=self._check_media(data.get("cover_media_id"), "cover_media_id"),
            **self.announcements.clean(
                data,
                post,
                online=values["status"] == CONTENT_STATUS_PUBLISHED,
                writer_id=writer_id,
            ),
        )
        return values

    def add_draft(self, data: dict) -> Post:
        """Add a draft nobody wrote yet, at the first free address (no commit).

        Args:
            data: Field values (see :meth:`create_post`); the slug comes from the title.

        Returns:
            The draft, without author.

        Raises:
            ValidationError: If a field is invalid.
        """
        base = self._make_slug(None, data["title"])
        slug, number = base, 1
        while self.posts.get_by_slug(slug) is not None:
            number += 1
            slug = f"{base}-{number}"
        # A template names no channel: nobody's rights to check.
        draft = {**data, "slug": slug, "status": CONTENT_STATUS_DRAFT}
        values = self._clean_post(draft, None, None)
        return self.posts.add(Post(**values))

    def create_post(self, data: dict, author_id: str | None, can_publish: bool = True) -> Post:
        """Create a news article.

        A published post without a date is dated now; a future date schedules it.

        Args:
            data: Field values (title, slug, excerpt, body_md, status,
                published_at as an aware datetime, cover, SEO fields, ``announce`` and
                ``announce_channel_id``).
            author_id: Discord ID of the author.
            can_publish: Whether the author may set a status other than draft.

        Returns:
            The created post.

        Raises:
            ValidationError: If a field is invalid or the slug is taken.
        """
        data = self._keep_status_unless_publisher(data, None, can_publish)
        values = self._clean_post(data, None, author_id)
        post = Post(**values, author_id=author_id, updated_by_id=author_id)
        self.posts.add(post)
        self._commit()
        logger.info(f"Post {post.id} created: {sanitize_log_value(post.slug)}")
        return post

    def update_post(
        self, post_id: int, data: dict, editor_id: str | None, can_publish: bool = True
    ) -> Post:
        """Update a news article; renaming a published post redirects its old URL.

        Args:
            post_id: Post ID.
            data: Field values (see :meth:`create_post`).
            editor_id: Discord ID of the editor.
            can_publish: Whether the editor may change the status.

        Returns:
            The updated post.

        Raises:
            ValidationError: If a field is invalid or the slug is taken.
            UnauthorizedError: ``PUBLISH_REQUIRED``: the post is published and the
                editor may not publish.
        """
        post = self.get_post(post_id)
        self._ensure_may_edit(post, can_publish)
        data = self._keep_status_unless_publisher(data, post.status, can_publish)
        values = self._clean_post(data, post, editor_id)
        if post.status == CONTENT_STATUS_PUBLISHED:
            self._redirect_moved_content(post_path(post.slug), post_path(values["slug"]))
        for key, value in values.items():
            setattr(post, key, value)
        post.updated_by_id = editor_id
        self._commit()
        logger.info(f"Post {post_id} updated")
        return post

    def delete_post(self, post_id: int) -> None:
        """Delete a news article.

        Args:
            post_id: Post ID.
        """
        post = self.get_post(post_id)
        self.posts.delete(post)
        self._commit()
        logger.info(f"Post {post_id} deleted")

    # ------------------------------------------------------------------
    # Redirections (admin)
    # ------------------------------------------------------------------

    def list_redirects_paginated(
        self, page: int = 1, per_page: int = 25, search: str | None = None
    ) -> Pagination:
        """Get a paginated, optionally searched, list of redirections.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            search: Optional term matched against source and target.

        Returns:
            Pagination result of Redirect instances.
        """
        return self.redirects.paginate(page=page, per_page=per_page, search=search)

    def _check_no_loop(self, source: str, target: str) -> None:
        """Refuse a redirection whose chain of targets comes back to its source.

        Args:
            source: Path redirected.
            target: Its destination.

        Raises:
            ValidationError: Code ``REDIRECT_LOOP``.
        """
        targets: dict[str | None, list[str]] = defaultdict(list)
        for redirect in self.redirects.get_all():
            targets[_redirect_key(redirect.source_path)].append(redirect.target_url)
        goal = _redirect_key(source)
        seen: set[str] = set()
        pending = [target]
        while pending:
            key = _redirect_key(pending.pop())
            if key == goal:
                raise ValidationError(
                    "Redirect loops onto itself.", field="target_url", code="REDIRECT_LOOP"
                )
            if key is not None and key not in seen:
                seen.add(key)
                pending += targets[key]

    def create_redirect(
        self, source_path: str, target_url: str, status_code: int = 301
    ) -> Redirect:
        """Create a redirection from an old public path.

        Args:
            source_path: Old path, starting with ``/`` (``https://club-jdr.fr``
                prefixes are stripped).
            target_url: Destination, site-relative path or absolute http(s) URL.
            status_code: 301 (permanent) or 302 (temporary).

        Returns:
            The created redirection.

        Raises:
            ValidationError: If a path is malformed, the source already
                redirects, the status code is unsupported or the redirection
                loops, directly or through others (``REDIRECT_LOOP``).
        """
        source = (source_path or "").strip()
        if "://" in source:
            source = "/" + source.split("://", 1)[1].partition("/")[2]
        target = (target_url or "").strip()
        if not source.startswith("/") or source.startswith("//"):
            raise ValidationError("Source must be a site path.", field="source_path")
        if not (target.startswith(("/", "https://", "http://")) and not target.startswith("//")):
            raise ValidationError("Target must be a path or an http(s) URL.", field="target_url")
        if status_code not in REDIRECT_STATUS_CODES:
            raise ValidationError("Unsupported status code.", field="status_code")
        if self.redirects.get_by_source(source) is not None:
            raise ValidationError("Source already redirects.", field="source_path", code="TAKEN")
        self._check_no_loop(source, target)
        redirect = Redirect(source_path=source, target_url=target, status_code=status_code)
        self.redirects.add(redirect)
        self._commit()
        logger.info(f"Redirect {redirect.id} created: {sanitize_log_value(source)}")
        return redirect

    def delete_redirect(self, redirect_id: int) -> None:
        """Delete a redirection.

        Args:
            redirect_id: Redirect ID.

        Raises:
            NotFoundError: If the redirection does not exist.
        """
        redirect = self.redirects.get_by_id(redirect_id)
        if redirect is None:
            raise NotFoundError(
                f"Redirect with id {redirect_id} not found",
                resource_type="redirect",
                resource_id=redirect_id,
            )
        self.redirects.delete(redirect)
        self._commit()
        logger.info(f"Redirect {redirect_id} deleted")
