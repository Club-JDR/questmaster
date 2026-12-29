"""Admins may post in any channel of the server; the postable channels' list is the delegates'

The composer and the articles' announcements now offer the server's text channels as the
scheduler last read them (the games' own left out) to the admins. The admin-managed list kept
under the ``discord_post_channels`` setting stays, as the channels where someone who is no
admin (a delegate of ``discord.send``, an article's writer) may post: nothing to change.

Revision ID: 4e8b2d6f1a3c
Revises: 9c3e5a7b1d2f
Create Date: 2026-12-28 23:30:00.000000

"""

# revision identifiers, used by Alembic.
revision = "4e8b2d6f1a3c"
down_revision = "9c3e5a7b1d2f"
branch_labels = None
depends_on = None


def upgrade():
    """Keeps the stored list: it is the delegates' now (its ``{"id", "label"}`` shape kept)."""


def downgrade():
    """Nothing to give back."""
