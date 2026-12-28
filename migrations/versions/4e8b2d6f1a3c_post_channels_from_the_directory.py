"""Admin messages may go to any channel of the server: the list of postable channels is gone

The composer and the articles' announcements now offer the server's text channels as the
scheduler last read them (the games' own left out), so the admin-managed list kept under the
``discord_post_channels`` setting is deleted.

Revision ID: 4e8b2d6f1a3c
Revises: 9c3e5a7b1d2f
Create Date: 2026-12-28 23:30:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "4e8b2d6f1a3c"
down_revision = "9c3e5a7b1d2f"
branch_labels = None
depends_on = None


def upgrade():
    """Deletes the stored list of postable channels."""
    op.execute("DELETE FROM app_setting WHERE key = 'discord_post_channels'")


def downgrade():
    """Nothing to give back: the list is not read any more, and an empty one was valid."""
