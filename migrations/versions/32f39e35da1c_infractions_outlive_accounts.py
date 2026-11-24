"""Infractions stay, under the member's Discord id, once their account is deleted

Revision ID: 32f39e35da1c
Revises: b8506df4c193
Create Date: 2026-11-24 12:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "32f39e35da1c"
down_revision = "b8506df4c193"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("infraction_user_id_fkey", "infraction", type_="foreignkey")


def downgrade():
    # The infractions of deleted members cannot refer to an account again.
    op.execute('DELETE FROM infraction WHERE user_id NOT IN (SELECT id FROM "user")')
    op.create_foreign_key(
        "infraction_user_id_fkey", "infraction", "user", ["user_id"], ["id"], ondelete="CASCADE"
    )
