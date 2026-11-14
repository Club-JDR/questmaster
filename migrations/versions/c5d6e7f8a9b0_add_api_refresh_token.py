"""Add the api_refresh_token table (rotating refresh tokens of API browser sessions)

The API's browser sessions keep an opaque refresh token in an HttpOnly cookie;
this table stores its hash, rotated on every use with reuse detection. See
CONSOLIDATED_PLAN, Priority 5 Phase 4 step 0.

Revision ID: c5d6e7f8a9b0
Revises: b2c3d4e5f6a7
Create Date: 2026-11-14 10:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c5d6e7f8a9b0"
down_revision = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "api_refresh_token",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("family_id", sa.String(length=32), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_api_refresh_token_token_hash"),
    )
    op.create_index("ix_api_refresh_token_user_id", "api_refresh_token", ["user_id"])
    op.create_index("ix_api_refresh_token_family_id", "api_refresh_token", ["family_id"])


def downgrade():
    op.drop_index("ix_api_refresh_token_family_id", table_name="api_refresh_token")
    op.drop_index("ix_api_refresh_token_user_id", table_name="api_refresh_token")
    op.drop_table("api_refresh_token")
