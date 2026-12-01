"""Game events: an `archive` action, so an archived game is no longer logged as deleted

Revision ID: e1a4c8b2d6f0
Revises: c7d1e5a9f3b2
Create Date: 2026-12-01 18:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "e1a4c8b2d6f0"
down_revision = "c7d1e5a9f3b2"
branch_labels = None
depends_on = None

#: The first event an archive wrote, now `archive` (it was `edit`).
ARCHIVED = "L'annonce a été archivée."
#: The second one, with the badges' outcome, now `edit` (it was `delete`): only
#: an archive ever wrote `delete`, its text always starting with this.
OUTCOME_PREFIX = "Annonce archivée. "


def upgrade():
    # A new enum value cannot be used in the transaction that adds it.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE action_type_enum ADD VALUE IF NOT EXISTS 'archive' AFTER 'delete'")
    bind = op.get_bind()
    bind.exec_driver_sql(
        "UPDATE game_event SET action = 'archive' WHERE action = 'edit' AND description = %(text)s",
        {"text": ARCHIVED},
    )
    bind.exec_driver_sql(
        "UPDATE game_event SET action = 'edit', description = substr(description, %(cut)s) "
        "WHERE action = 'delete' AND description LIKE %(prefix)s",
        {"cut": len(OUTCOME_PREFIX) + 1, "prefix": OUTCOME_PREFIX + "%"},
    )


def downgrade():
    # PostgreSQL cannot drop an enum value: `archive` stays in the type, unused.
    bind = op.get_bind()
    bind.exec_driver_sql(
        "UPDATE game_event SET action = 'delete', description = %(prefix)s || description "
        "WHERE action = 'edit' AND description IN "
        "('Badges distribués.', 'Badges non-distribués.', "
        "'Échec de la distribution de certains badges.')",
        {"prefix": OUTCOME_PREFIX},
    )
    bind.exec_driver_sql(
        "UPDATE game_event SET action = 'edit' WHERE action = 'archive'",
    )
