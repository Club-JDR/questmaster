"""The votes for or against under which an admins' vote decides nothing, kept by each vote

Until now the minimum was fixed at 3: the votes already asked keep it.

Revision ID: f8b2d4a6c1e3
Revises: e7a9c1b3d5f8
Create Date: 2026-12-28 12:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "f8b2d4a6c1e3"
down_revision = "e7a9c1b3d5f8"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "decision", sa.Column("min_votes", sa.Integer(), nullable=False, server_default="3")
    )
    op.add_column("project_validation", sa.Column("min_votes", sa.Integer(), nullable=True))
    op.execute("UPDATE project_validation SET min_votes = 3 WHERE kind = 'validation'")


def downgrade():
    op.drop_column("project_validation", "min_votes")
    op.drop_column("decision", "min_votes")
