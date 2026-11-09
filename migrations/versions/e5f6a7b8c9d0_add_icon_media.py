"""Add media library icons to systems and VTTs.

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-11-09 18:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "e5f6a7b8c9d0"
down_revision = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None

TABLES = ("system", "vtt")


def upgrade():
    for table in TABLES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column("icon_media_id", sa.Integer(), nullable=True))
            batch_op.create_foreign_key(
                f"{table}_icon_media_id_fkey",
                "media",
                ["icon_media_id"],
                ["id"],
                ondelete="SET NULL",
            )


def downgrade():
    for table in TABLES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_constraint(f"{table}_icon_media_id_fkey", type_="foreignkey")
            batch_op.drop_column("icon_media_id")
