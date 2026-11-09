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
# QuestMaster admin, and imported from WordPress: Markdown mixed with HTML.
# Raw HTML is therefore parsed, then sanitized like the rest: formatting tags
# only, no script/iframe/event handler, and inline styles reduced to a safe
# text alignment (the site's stylesheet owns colours, fonts and spacing).
_content_md = (
    MarkdownIt("commonmark", {"html": True, "linkify": True}).enable("linkify").enable("table")
)
_CONTENT_TAGS = _ALLOWED_TAGS | {
    "img",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
    "caption",
    "div",
    "span",
    "b",
    "i",
    "u",
    "s",
    "sub",
    "sup",
    "small",
    "mark",
    "figure",
    "figcaption",
}
_STYLED_TAGS = ("p", "div", "span", "th", "td", "h2", "h3", "h4", "h5", "h6", "figure")
_CONTENT_ATTRIBUTES = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title", "width", "height"},
    **{tag: {"style"} for tag in _STYLED_TAGS},
}
_CONTENT_LINK_REL = "noopener noreferrer"
# `justify` is left out on purpose: uneven word spacing hinders reading
# (WCAG 1.4.8); WordPress content uses it a lot.
_ALLOWED_TEXT_ALIGN = frozenset({"left", "center", "right"})


def _filter_content_attribute(_tag: str, attribute: str, value: str) -> str | None:
    """Keep only a safe ``text-align`` declaration from inline styles.

    Args:
        _tag: Element name (unused).
        attribute: Attribute name.
        value: Attribute value.

    Returns:
        The value to keep, or None to drop the attribute.
    """
    if attribute != "style":
        return value
    for declaration in value.split(";"):
        name, _, raw = declaration.partition(":")
        if name.strip().lower() == "text-align" and raw.strip().lower() in _ALLOWED_TEXT_ALIGN:
            return f"text-align: {raw.strip().lower()}"
    return None


def render_content_markdown(text: str | None) -> Markup:
    """Render public site content (Markdown and HTML) to sanitized HTML.

    Like :func:`render_markdown`, but raw HTML is accepted (and sanitized),
    images (lazy-loaded) and tables are allowed, and single newlines do not
    become line breaks.

    Args:
        text: Markdown source text, possibly mixed with HTML, or None/empty.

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
        attribute_filter=_filter_content_attribute,
    )
    return Markup(clean)
