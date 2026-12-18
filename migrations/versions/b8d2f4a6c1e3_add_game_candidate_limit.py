"""Games picking their players: an optional limit of applicants

Revision ID: b8d2f4a6c1e3
Revises: a9c3e7f1b5d2
Create Date: 2026-12-18 10:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "b8d2f4a6c1e3"
down_revision = "a9c3e7f1b5d2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("game", sa.Column("candidate_limit", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("game", "candidate_limit")
