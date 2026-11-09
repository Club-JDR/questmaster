"""Add a parent page to pages (one level of sub-pages).

A page may sit under a parent page, which prefixes its URL
(``/jeux/dnd/``). Slugs are then only unique among siblings, top-level pages
included (NULLS NOT DISTINCT, PostgreSQL 15+).

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-11-09 20:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "f6a7b8c9d0e1"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("page", schema=None) as batch_op:
        batch_op.add_column(sa.Column("parent_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("page_parent_id_fkey", "page", ["parent_id"], ["id"])
        batch_op.create_index("ix_page_parent_id", ["parent_id"], unique=False)
        batch_op.drop_constraint("page_slug_key", type_="unique")
        batch_op.create_unique_constraint(
            "uq_page_parent_slug", ["parent_id", "slug"], postgresql_nulls_not_distinct=True
        )


def downgrade():
    with op.batch_alter_table("page", schema=None) as batch_op:
        batch_op.drop_constraint("uq_page_parent_slug", type_="unique")
        batch_op.create_unique_constraint("page_slug_key", ["slug"])
        batch_op.drop_index("ix_page_parent_id")
        batch_op.drop_constraint("page_parent_id_fkey", type_="foreignkey")
        batch_op.drop_column("parent_id")
