"""What Discord shows of a news article of the public site."""

from config.constants import DISCORD_EMBED_DESCRIPTION_MAX, EMBED_COLOR_BLUE
from config.settings import Settings
from core.models import Post
from core.utils.media import media_url
from core.utils.url import post_path

_TITLE_LIMIT = 256  # Discord's


def post_message(post: Post) -> dict:
    """The announcement of an article.

    Args:
        post: The article, online.

    Returns:
        Its ``content`` and ``embeds``: title, link, excerpt and image.
    """
    embed = {
        "title": post.title[:_TITLE_LIMIT],
        "url": f"{Settings.SITE_BASE_URL}{post_path(post.slug)}",
        "color": EMBED_COLOR_BLUE,
    }
    summary = post.excerpt or post.meta_description
    if summary:
        embed["description"] = summary[:DISCORD_EMBED_DESCRIPTION_MAX]
    image = post.cover or post.og_image
    if image:
        embed["image"] = {"url": media_url(image)}
    return {"content": "📰 Nouvelle actualité sur le site du club", "embeds": [embed]}
