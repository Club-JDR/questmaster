"""A project's task may stay out of the admins' channel

A task created from a project's card is now posted in #admin-todo only when the admin ticks it;
the others live on the project's card and the todo page, recalled in the project's post. The
tasks already there stay posted.

Revision ID: b3d5f7a9c2e4
Revises: 4e8b2d6f1a3c
Create Date: 2026-12-30 12:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "b3d5f7a9c2e4"
down_revision = "4e8b2d6f1a3c"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "todo", sa.Column("in_channel", sa.Boolean(), nullable=False, server_default=sa.true())
    )


def downgrade():
    op.drop_column("todo", "in_channel")
