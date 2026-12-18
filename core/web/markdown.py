"""Markdown rendering to sanitized HTML, shared by every app.

Three profiles: ``render_markdown`` for member-authored text (game description
and complement, system pages: strict, no raw HTML, no images),
``render_message_markdown`` for kudos and gratitude letters (the same, plus
Giphy and Tenor GIFs), and
``render_content_markdown`` / ``render_content_with_toc`` for the public
site's editorial content (admin-authored: sanitized HTML, images, tables).

Markdown source is the only thing ever persisted; rendering to sanitized HTML
happens on read, here.
"""

import html
import re

import nh3
from markdown_it import MarkdownIt
from markupsafe import Markup, escape
from slugify import slugify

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
        schemes allowlisted), safe to embed unescaped.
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


# Kudos and gratitude letters: the member profile, plus images, but only GIFs
# from Giphy and Tenor over https (nothing stored here, nothing from an unknown
# host). They load lazily and without a referrer, so these hosts never learn
# which page of the club shows them.
_MESSAGE_IMAGE_HOST = re.compile(
    r"^(media\d*\.giphy\.com|i\.giphy\.com|media\d*\.tenor\.com|c\.tenor\.com)$"
)
_MESSAGE_TAGS = _ALLOWED_TAGS | {"img"}
_MESSAGE_ATTRIBUTES = {**_ALLOWED_ATTRIBUTES, "img": {"src", "alt"}}
_IMAGE_WITHOUT_SOURCE = re.compile(r"<img(?![^>]*\ssrc=)[^>]*>")


def is_message_image(url: str) -> bool:
    """Whether an image may be shown in a kudos or a letter (a Giphy or Tenor GIF).

    Args:
        url: The image's address.

    Returns:
        True for an https address on an allowed host.
    """
    match = re.match(r"^https://([^/:?#]+)/", url or "")
    return bool(match and _MESSAGE_IMAGE_HOST.match(match.group(1).lower()))


def _message_attribute(tag: str, attribute: str, value: str) -> str | None:
    """Drop an image's source from an unknown host (the image is then removed)."""
    if tag == "img" and attribute == "src" and not is_message_image(value):
        return None
    return value


def render_message_markdown(text: str | None) -> Markup:
    """Render a kudos or letter's Markdown: ``render_markdown`` plus Giphy and Tenor GIFs.

    Args:
        text: Markdown source text, or None/empty.

    Returns:
        Sanitized HTML, safe to embed unescaped; an image from any other host is
        removed.
    """
    if not text:
        return Markup("")
    clean = nh3.clean(
        _md.render(text),
        tags=_MESSAGE_TAGS,
        attributes=_MESSAGE_ATTRIBUTES,
        attribute_filter=_message_attribute,
        url_schemes=_ALLOWED_URL_SCHEMES,
        link_rel=_LINK_REL,
        set_tag_attribute_values={"img": {"loading": "lazy", "referrerpolicy": "no-referrer"}},
    )
    return Markup(_IMAGE_WITHOUT_SOURCE.sub("", clean))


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
    # Collapsible blocks (pages merged from WordPress sub-pages).
    "details",
    "summary",
    # Definition lists ("En bref" fact boxes).
    "dl",
    "dt",
    "dd",
}
_STYLED_TAGS = ("p", "div", "span", "th", "td", "h2", "h3", "h4", "h5", "h6", "figure")
_CONTENT_ATTRIBUTES = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title", "width", "height"},
    # Anchor of a collapsible block (old sub-page URLs redirect to it).
    "details": {"id"},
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
        A ``Markup`` instance, safe to embed unescaped.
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
    return Markup(_wrap_tables(clean))


_EMPHASIS = re.compile(r"\*([^*\n]+)\*")


def render_title(text: str | None) -> Markup:
    """Render a one-line title: plain text, whose ``*…*`` parts become ``<em>``.

    Args:
        text: Title source, or None/empty.

    Returns:
        Escaped HTML, safe to embed unescaped in a heading.
    """
    return Markup(_EMPHASIS.sub(r"<em>\1</em>", str(escape(text or ""))))


# A wide table scrolls sideways inside the text column: the scrolling box must
# be reachable and named for keyboard users (WCAG 2.1.1, axe
# "scrollable-region-focusable"). Added after sanitizing: content cannot set it.
_TABLE_OPEN_RE = re.compile(r"<table\b")
_TABLE_SCROLLER = '<div class="tableau-defile" role="region" tabindex="0" aria-label="Tableau">'


def _wrap_tables(rendered: str) -> str:
    """Wrap each table of sanitized HTML in a focusable, labelled scroll box."""
    wrapped = _TABLE_OPEN_RE.sub(_TABLE_SCROLLER + "<table", rendered)
    return wrapped.replace("</table>", "</table></div>")


# Table of contents: section headings of the rendered content get an anchor.
# Ids are generated here, after sanitizing (content cannot set its own ids),
# from the heading text. Headings inside a collapsible block are skipped: a
# link to them would land in a closed <details>.
_TOC_TOKEN_RE = re.compile(r"<details\b[^>]*>|</details>|<(h[23])(\s[^>]*)?>(.*?)</\1>", re.S)
_TAG_RE = re.compile(r"<[^>]+>")


def render_content_with_toc(text: str | None) -> tuple[Markup, list[dict[str, str]]]:
    """Render public site content and list its sections for a table of contents.

    The sections are the ``<h2>`` outside collapsible blocks, or the ``<h3>``
    when the content has no such ``<h2>``; each gets a unique ``id``.

    Args:
        text: Markdown source text, possibly mixed with HTML, or None/empty.

    Returns:
        The rendered HTML (with heading ids) and ``{"id", "title"}`` entries,
        in document order.
    """
    rendered = str(render_content_markdown(text))
    headings = []  # (match, level) of the headings outside <details>
    depth = 0
    for match in _TOC_TOKEN_RE.finditer(rendered):
        token = match.group(0)
        if token.startswith("<details"):
            depth += 1
        elif token == "</details>":
            depth = max(0, depth - 1)
        elif depth == 0:
            headings.append(match)
    levels = {m.group(1) for m in headings}
    level = "h2" if "h2" in levels else "h3"
    chosen = [m for m in headings if m.group(1) == level]

    toc, used, pieces, last = [], set(), [], 0
    for match in chosen:
        title = html.unescape(_TAG_RE.sub("", match.group(3))).strip()
        base = slugify(title) or "section"
        anchor, n = base, 2
        while anchor in used:
            anchor, n = f"{base}-{n}", n + 1
        used.add(anchor)
        toc.append({"id": anchor, "title": title})
        attrs = match.group(2) or ""
        pieces += [
            rendered[last : match.start()],
            f'<{level} id="{anchor}"{attrs}>{match.group(3)}</{level}>',
        ]
        last = match.end()
    pieces.append(rendered[last:])
    return Markup("".join(pieces)), toc


# Leeway and ellipsis of Jinja's ``truncate`` filter.
_SUMMARY_LEEWAY = 5
_SUMMARY_END = "..."


def content_summary(text: str | None, length: int) -> str:
    """Plain-text start of public site content, for a preview card.

    The content is rendered, its tags stripped and whitespace collapsed, then
    cut at a word boundary like Jinja's ``striptags | truncate(length)``: a
    text up to ``length`` + 5 characters is kept whole.

    Args:
        text: Markdown source text, possibly mixed with HTML, or None/empty.
        length: Maximum length of the summary, ellipsis included.

    Returns:
        The summary (empty for empty content).
    """
    plain = render_content_markdown(text).striptags()
    if len(plain) <= length + _SUMMARY_LEEWAY:
        return plain
    return plain[: length - len(_SUMMARY_END)].rsplit(" ", 1)[0] + _SUMMARY_END
