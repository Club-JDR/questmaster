"""An API session opened by an admin as another user (view-as)

Revision ID: a9f1e2d3c4b5
Revises: b3c4d5e6f7a8
Create Date: 2026-11-22 22:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "a9f1e2d3c4b5"
down_revision = "b3c4d5e6f7a8"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "api_refresh_token",
        sa.Column(
            "impersonator_id",
            sa.String(),
            sa.ForeignKey(
                "user.id", name="api_refresh_token_impersonator_id_fkey", ondelete="CASCADE"
            ),
            nullable=True,
        ),
    )


def downgrade():
    op.drop_column("api_refresh_token", "impersonator_id")
