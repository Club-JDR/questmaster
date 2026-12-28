"""An infraction keeps its moderation post, the bot's message in it, and the task it came from

The free link stays for the old infractions; a new one's link is derived from its post.

Revision ID: 9c3e5a7b1d2f
Revises: 7b2d4f6a8c1e
Create Date: 2026-12-28 23:30:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "9c3e5a7b1d2f"
down_revision = "7b2d4f6a8c1e"
branch_labels = None
depends_on = None


def upgrade():
    """Adds the post, the bot's message in it and the task to the infractions."""
    op.add_column("infraction", sa.Column("moderation_post_id", sa.String(), nullable=True))
    op.add_column("infraction", sa.Column("post_message_id", sa.String(), nullable=True))
    op.add_column("infraction", sa.Column("todo_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "infraction_todo_id_fkey", "infraction", "todo", ["todo_id"], ["id"], ondelete="SET NULL"
    )
    op.create_index("ix_infraction_todo_id", "infraction", ["todo_id"])


def downgrade():
    """Drops them; the links derived from the posts stay."""
    op.drop_index("ix_infraction_todo_id", table_name="infraction")
    op.drop_constraint("infraction_todo_id_fkey", "infraction", type_="foreignkey")
    op.drop_column("infraction", "todo_id")
    op.drop_column("infraction", "post_message_id")
    op.drop_column("infraction", "moderation_post_id")
