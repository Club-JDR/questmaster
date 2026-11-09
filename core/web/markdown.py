"""Markdown rendering for user-authored game text (description, complement).

Markdown source is the only thing ever persisted; rendering to sanitized HTML
happens on read, here.
"""

import nh3
from markdown_it import MarkdownIt
from markupsafe import Markup

# Raw HTML is disabled (any literal HTML in the source is escaped by
# markdown-it, not passed through); linkify turns bare URLs into links;
# breaks turns a single newline into <br>, matching the previous
# `whitespace-pre-line` + `urlize` line-break behaviour.
_md = MarkdownIt("commonmark", {"html": False, "linkify": True, "breaks": True}).enable("linkify")

# Kept deliberately small: enough for prose formatting, no images (games
# already have a dedicated `img` field) and no raw HTML passthrough.
_ALLOWED_TAGS = {
    "p",
    "br",
    "strong",
    "em",
    "a",
    "ul",
    "ol",
    "li",
    "blockquote",
    "code",
    "pre",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "del",
}
_ALLOWED_ATTRIBUTES = {"a": {"href", "title"}}
_ALLOWED_URL_SCHEMES = {"http", "https", "mailto"}
_LINK_REL = "noopener noreferrer nofollow ugc"


def render_markdown(text: str | None) -> Markup:
    """Render Markdown source to sanitized, safe-to-embed HTML.

    Args:
        text: Markdown source text, or None/empty.

    Returns:
        A ``Markup`` instance wrapping HTML that has been through
        markdown-it-py (raw HTML disabled) and then nh3 (tags/attributes/URL
        schemes allowlisted), safe to render unescaped in Jinja.
    """
    if not text:
        return Markup("")

    html = _md.render(text)
    clean = nh3.clean(
        html,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRIBUTES,
        url_schemes=_ALLOWED_URL_SCHEMES,
        link_rel=_LINK_REL,
    )
    return Markup(clean)


# Public site content (pages, news) is written by trusted editors in the
# QuestMaster admin: it may also hold images (from the media library) and
# tables. Plain CommonMark line breaks, unlike the chat-like game texts.
_content_md = (
    MarkdownIt("commonmark", {"html": False, "linkify": True}).enable("linkify").enable("table")
)
_CONTENT_TAGS = _ALLOWED_TAGS | {"img", "table", "thead", "tbody", "tr", "th", "td"}
_CONTENT_ATTRIBUTES = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title"},
    "th": {"style"},
    "td": {"style"},
}
_CONTENT_LINK_REL = "noopener noreferrer"


def render_content_markdown(text: str | None) -> Markup:
    """Render public site content (Markdown) to sanitized HTML.

    Like :func:`render_markdown`, with images (lazy-loaded) and tables
    allowed, and without the single-newline line breaks.

    Args:
        text: Markdown source text, or None/empty.

    Returns:
        A ``Markup`` instance, safe to render unescaped in Jinja.
    """
    if not text:
        return Markup("")

    clean = nh3.clean(
        _content_md.render(text),
        tags=_CONTENT_TAGS,
        attributes=_CONTENT_ATTRIBUTES,
        url_schemes=_ALLOWED_URL_SCHEMES,
        link_rel=_CONTENT_LINK_REL,
        set_tag_attribute_values={"img": {"loading": "lazy"}},
    )
    return Markup(clean)
