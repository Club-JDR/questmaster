"""Add a member's gender and experience to user

Revision ID: b7e3a9c5d2f8
Revises: a6d2f8b4c1e7
Create Date: 2026-12-20 18:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "b7e3a9c5d2f8"
down_revision = "a6d2f8b4c1e7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("user", sa.Column("gender", sa.String(length=16), nullable=True))
    op.add_column(
        "user", sa.Column("gender_shown", sa.Boolean(), nullable=False, server_default="false")
    )
    op.add_column("user", sa.Column("experience", sa.SmallInteger(), nullable=True))
    op.add_column(
        "user",
        sa.Column("experience_shown", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade():
    op.drop_column("user", "experience_shown")
    op.drop_column("user", "experience")
    op.drop_column("user", "gender_shown")
    op.drop_column("user", "gender")
