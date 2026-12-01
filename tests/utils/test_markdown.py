"""Unit tests for core.web.markdown module."""

from markupsafe import Markup

from core.web.markdown import (
    content_summary,
    is_message_image,
    render_content_markdown,
    render_content_with_toc,
    render_markdown,
    render_message_markdown,
)


class TestRenderMarkdownFormatting:
    def test_empty_and_none_render_to_empty_markup(self):
        assert render_markdown(None) == ""
        assert render_markdown("") == ""
        assert isinstance(render_markdown(None), Markup)

    def test_bold_and_italic(self):
        html = render_markdown("**bold** and *italic*")
        assert "<strong>bold</strong>" in html
        assert "<em>italic</em>" in html

    def test_single_newline_becomes_br(self):
        html = render_markdown("Line one\nLine two")
        assert "<br" in html
        assert "<p>Line one<br" in html

    def test_paragraph_break_on_blank_line(self):
        html = render_markdown("Para one\n\nPara two")
        assert html.count("<p>") == 2

    def test_list_rendering(self):
        html = render_markdown("- item1\n- item2")
        assert "<ul>" in html
        assert html.count("<li>") == 2

    def test_heading_rendering(self):
        html = render_markdown("# Title")
        assert "<h1>Title</h1>" in html

    def test_blockquote_rendering(self):
        html = render_markdown("> a quote")
        assert "<blockquote>" in html

    def test_link_rendering_with_safe_rel(self):
        html = render_markdown("[club](https://example.com)")
        assert 'href="https://example.com"' in html
        assert "noopener" in html
        assert "noreferrer" in html

    def test_autolink_bare_url(self):
        html = render_markdown("Check https://example.com out")
        assert '<a href="https://example.com"' in html

    def test_result_is_markup_safe_for_jinja(self):
        html = render_markdown("<not-escaped-twice>")
        # Markup instances are not re-escaped by Jinja's |safe/autoescape.
        assert isinstance(html, Markup)


class TestRenderMarkdownXSS:
    def test_script_tag_is_neutralized(self):
        html = render_markdown("<script>alert(1)</script>")
        assert "<script" not in html
        assert "alert(1)" not in html or "&lt;script&gt;" in html

    def test_img_onerror_is_stripped(self):
        # Raw HTML is disabled at the markdown-it level, so the whole tag is
        # rendered as inert escaped text (`&lt;img ...&gt;`), not a live tag.
        html = render_markdown('<img src=x onerror="alert(1)">')
        assert "<img" not in html
        assert "&lt;img" in html

    def test_javascript_scheme_link_is_neutralized(self):
        html = render_markdown("[click me](javascript:alert(1))")
        assert 'href="javascript' not in html

    def test_data_scheme_link_is_neutralized(self):
        html = render_markdown("[click me](data:text/html,<script>alert(1)</script>)")
        assert 'href="data' not in html

    def test_inline_html_event_handler_is_escaped(self):
        html = render_markdown('<div onclick="alert(1)">hi</div>')
        assert "<div" not in html
        assert "&lt;div" in html

    def test_raw_iframe_is_stripped(self):
        html = render_markdown('<iframe src="https://evil.example"></iframe>')
        assert "<iframe" not in html

    def test_markdown_image_syntax_is_stripped(self):
        # Images are intentionally not part of the allowed tag set: games
        # already have a dedicated `img` field for their cover image.
        html = render_markdown("![alt](https://evil.example/x.png)")
        assert "<img" not in html

    def test_style_attribute_is_stripped_from_links(self):
        html = render_markdown('[link](https://example.com "title")')
        assert "style=" not in html


# -- Public site content (render_content_markdown) ---------------------------


def test_content_markdown_renders_wordpress_html_mixed_with_markdown():
    source = (
        "## La Vie du Club\r\n\r\n"
        '<div style="text-align: justify;">\r\n'
        '  <p style="margin-bottom: 0.8em;">Avec <strong>Axel</strong> et '
        '<a href="https://www.youtube.com/watch?v=x">la vidéo</a>.</p>\r\n'
        "</div>\r\n"
    )

    html = str(render_content_markdown(source))

    assert "&lt;" not in html
    assert "<h2>La Vie du Club</h2>" in html
    assert "<div>" in html  # justify dropped (WCAG 1.4.8)
    assert "<p>Avec <strong>Axel</strong>" in html  # margin dropped
    assert '<a href="https://www.youtube.com/watch?v=x" rel="noopener noreferrer">' in html


def test_content_markdown_keeps_only_safe_text_alignment():
    html = str(
        render_content_markdown(
            '<p style="color: red; text-align: CENTER">a</p><span style="color:green">b</span>'
        )
    )

    assert '<p style="text-align: center">a</p>' in html
    assert "<span>b</span>" in html


def test_content_markdown_strips_dangerous_html():
    html = str(
        render_content_markdown(
            "<script>alert(1)</script><iframe src='https://evil.example'></iframe>"
            '<a href="javascript:alert(1)" onclick="x">lien</a>'
            '<img src="https://club-jdr.fr/media/a.webp" onerror="alert(1)" alt="Logo">'
        )
    )

    assert "script" not in html
    assert "iframe" not in html
    assert "javascript" not in html
    assert "onclick" not in html and "onerror" not in html
    assert '<img src="https://club-jdr.fr/media/a.webp" alt="Logo" loading="lazy">' in html


def test_content_markdown_renders_tables_and_images():
    html = str(
        render_content_markdown("![Table](https://x/a.webp)\n\n| a | b |\n|---|---|\n| 1 | 2 |")
    )

    assert '<img src="https://x/a.webp" alt="Table" loading="lazy">' in html
    assert "<table>" in html


def test_content_markdown_wraps_tables_in_a_focusable_scroll_box():
    html = str(
        render_content_markdown("| a |\n|---|\n| 1 |\n\n<table><tr><td>x</td></tr></table>")
    )

    box = '<div class="tableau-defile" role="region" tabindex="0" aria-label="Tableau">'
    assert html.count(box + "<table>") == 2
    assert html.count("</table></div>") == 2


def test_content_markdown_cannot_forge_the_table_box():
    html = str(render_content_markdown('<div tabindex="0" role="region">x</div>'))

    assert "tabindex" not in html


def test_content_markdown_keeps_collapsible_blocks_with_their_anchor():
    html = str(
        render_content_markdown(
            '<details id="equipement" open onclick="x"><summary>Équipement</summary>'
            "<p>Revolvers</p></details>"
        )
    )

    assert '<details id="equipement"><summary>Équipement</summary>' in html
    assert "onclick" not in html


def test_content_with_toc_anchors_top_level_sections_only():
    html, toc = render_content_with_toc(
        "## Géographie\n\nTexte.\n\n## Géographie\n\n### Détail\n\n"
        '<details id="x"><summary>Bloc</summary><h2>Caché</h2></details>\n\n'
        "## L'<em>histoire</em>\n"
    )

    assert toc == [
        {"id": "geographie", "title": "Géographie"},
        {"id": "geographie-2", "title": "Géographie"},
        {"id": "l-histoire", "title": "L'histoire"},
    ]
    assert '<h2 id="geographie">Géographie</h2>' in html
    assert '<h2 id="l-histoire">L\'<em>histoire</em></h2>' in html
    assert "<h2>Caché</h2>" in html  # inside a collapsible block: no anchor
    assert "<h3>Détail</h3>" in html


def test_content_with_toc_falls_back_to_h3_and_handles_empty():
    _, toc = render_content_with_toc("### Système\n\n### Combat\n")

    assert [s["id"] for s in toc] == ["systeme", "combat"]
    assert render_content_with_toc(None) == ("", [])


def test_content_markdown_keeps_definition_lists():
    html = str(render_content_markdown("<dl><dt>Genre</dt><dd>High fantasy</dd></dl>"))

    assert html == "<dl><dt>Genre</dt><dd>High fantasy</dd></dl>"


def test_content_summary_strips_tags_and_cuts_at_a_word():
    text = "**Un** monde &amp; ses légendes.\n\n" + "Encore du texte. " * 20

    summary = content_summary(text, 40)

    assert summary == "Un monde & ses légendes. Encore du..."
    assert len(summary) <= 40


def test_content_summary_keeps_a_short_text_whole():
    assert content_summary("Court *texte*.", 160) == "Court texte."
    # Up to five characters of leeway, like Jinja's truncate.
    assert content_summary("a" * 44, 40) == "a" * 44
    assert content_summary(None, 160) == ""


class TestRenderMessageMarkdown:
    def test_keeps_giphy_and_tenor_gifs_lazy_and_without_referrer(self):
        html = str(
            render_message_markdown(
                "**Merci** ![danse](https://media2.giphy.com/media/x/giphy.gif)"
            )
        )

        assert "<strong>Merci</strong>" in html
        assert 'src="https://media2.giphy.com/media/x/giphy.gif"' in html
        assert 'loading="lazy"' in html and 'referrerpolicy="no-referrer"' in html
        assert is_message_image("https://media.tenor.com/abc/tenor.gif")

    def test_drops_images_from_elsewhere_or_over_http(self):
        for url in (
            "https://evil.example/a.gif",
            "http://i.giphy.com/a.gif",
            "https://giphy.com.evil.example/a.gif",
        ):
            assert "<img" not in str(render_message_markdown(f"![x]({url})")), url

    def test_raw_html_stays_escaped(self):
        html = str(
            render_message_markdown('<img src="https://i.giphy.com/a.gif" onerror="alert(1)">')
        )

        assert "<img" not in html and "&lt;img" in html
