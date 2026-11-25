"""Widen ``game.session_length`` to the 24 hours the form and the API accept

``DECIMAL(2, 1)`` stopped at 9.9. The downgrade fails while a game lasts longer:
shorten it first, rather than losing its length silently.

Revision ID: a7c4e2f9d1b3
Revises: 32f39e35da1c
Create Date: 2026-11-25 16:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "a7c4e2f9d1b3"
down_revision = "32f39e35da1c"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "game",
        "session_length",
        existing_type=sa.DECIMAL(2, 1),
        type_=sa.DECIMAL(3, 1),
        existing_nullable=False,
    )


def downgrade():
    op.alter_column(
        "game",
        "session_length",
        existing_type=sa.DECIMAL(3, 1),
        type_=sa.DECIMAL(2, 1),
        existing_nullable=False,
    )
