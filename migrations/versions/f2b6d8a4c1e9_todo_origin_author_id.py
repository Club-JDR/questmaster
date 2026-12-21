"""The Discord id of the member whose message became a task, named in its moderation post

Revision ID: f2b6d8a4c1e9
Revises: e7a1c4b9d2f6
Create Date: 2026-12-21 23:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "f2b6d8a4c1e9"
down_revision = "e7a1c4b9d2f6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("todo", sa.Column("origin_author_id", sa.String(), nullable=True))


def downgrade():
    op.drop_column("todo", "origin_author_id")
