"""app_setting.updated_at with a time zone, as its model declares

Revision ID: b8506df4c193
Revises: b7bdf73afaee
Create Date: 2026-11-24 10:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "b8506df4c193"
down_revision = "b7bdf73afaee"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "app_setting",
        "updated_at",
        type_=sa.DateTime(timezone=True),
        existing_nullable=False,
        postgresql_using="updated_at AT TIME ZONE 'UTC'",
    )


def downgrade():
    op.alter_column(
        "app_setting",
        "updated_at",
        type_=sa.DateTime(),
        existing_nullable=False,
        postgresql_using="updated_at AT TIME ZONE 'UTC'",
    )
