"""Slash commands written in a text (`` `/signaler …` ``), linked to their help on QuestMaster.

Applied to HTML already rendered and sanitized: the markup added is this module's own.
"""

import re
from collections.abc import Collection

#: Where the commands are explained, each under ``#commande-<name>``.
COMMANDS_PATH = "/aide/commandes-discord/"

#: Inline code starting with a command, and what comes before it: a link or a code block
#: already holding it is left as it is.
_CODE = re.compile(r"(<a\b[^>]*>|<pre>)?<code>/([a-z0-9_-]{1,32})((?:\s[^<]*)?)</code>")


def command_anchor(name: str) -> str:
    """A command's place on the commands' page.

    Args:
        name: The command, without its slash.

    Returns:
        ``commande-<name>``.
    """
    return f"commande-{name}"


def link_commands(rendered: str, names: Collection[str], base_url: str = "") -> str:
    """Make each command written as inline code a link to its help, with a tooltip.

    Args:
        rendered: Sanitized HTML.
        names: The commands that exist, without their slash.
        base_url: QuestMaster's address, for a page served elsewhere (empty on QuestMaster).

    Returns:
        The HTML, known commands linked.
    """

    def linked(match: re.Match) -> str:
        if match[1] or match[2] not in names:
            return match[0]
        tip = f"Aide de la commande /{match[2]}"
        url = f"{base_url}{COMMANDS_PATH}#{command_anchor(match[2])}"
        return (
            f'<a href="{url}" class="command-link tooltip" data-tip="{tip}">'
            f"<code>/{match[2]}{match[3]}</code>"
            f'<span class="sr-only"> ({tip[0].lower()}{tip[1:]})</span></a>'
        )

    return _CODE.sub(linked, rendered)
