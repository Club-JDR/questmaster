"""Tests for the channels named in texts (clickable on Discord, linked on a page), and the
commands linked to their help."""

from core.utils.command_links import link_commands
from core.utils.discord_channels import channel_url, link_channels, mention_channels


def test_discord_shows_the_channel_itself():
    assert mention_channels("Passez par <#531752|👋︱accueil> puis <#42>.") == (
        "Passez par <#531752> puis <#42>."
    )
    assert mention_channels("#accueil reste du texte") == "#accueil reste du texte"
    assert mention_channels("") == ""


def test_a_page_links_the_channel_by_its_label():
    url = channel_url("789", "531752")
    assert url == "https://discord.com/channels/789/531752"
    assert link_channels("Voir <#531752|👋︱accueil>.", "789") == f"Voir [👋︱accueil]({url})."
    assert link_channels("<#9>", None) == "[salon Discord](https://discord.com/channels/@me/9)"
    assert link_channels("#accueil", "789") == "#accueil"  # a name alone is plain text


def test_commands_written_as_code_link_to_their_help():
    html = (
        "<p><code>/signaler message: x</code>, <code>/inconnue</code>, "
        '<a href="/x"><code>/info</code></a></p><pre><code>/info\n</code></pre>'
    )
    linked = link_commands(html, {"signaler", "info"}, "https://qm.example")
    assert linked.startswith(
        '<p><a href="https://qm.example/aide/commandes-discord/#commande-signaler" '
        'class="command-link tooltip" data-tip="Aide de la commande /signaler">'
        "<code>/signaler message: x</code>"
        '<span class="sr-only"> (aide de la commande /signaler)</span></a>'
    )
    assert "<code>/inconnue</code>" in linked  # not a command
    assert linked.count("command-link") == 1  # a link or a code block keeps its code
