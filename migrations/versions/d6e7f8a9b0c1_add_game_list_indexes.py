"""Add the indexes the game lists, the calendar and "games I follow" query on

``game (status, date)`` for the lists, ``game (gm_id, date)`` replacing the
single-column ``gm_id`` index it covers, ``game.system_id`` and
``game.special_event_id`` (system pages, event lists), ``game_session.start``
(calendar, reminders) and ``game_viewer.user_id``. See CONSOLIDATED_PLAN,
Priority 6.

Revision ID: d6e7f8a9b0c1
Revises: c5d6e7f8a9b0
Create Date: 2026-11-14 23:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "d6e7f8a9b0c1"
down_revision = "c5d6e7f8a9b0"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_game_status_date", "game", ["status", "date"])
    op.create_index("ix_game_gm_date", "game", ["gm_id", "date"])
    op.drop_index("ix_game_gm_id", table_name="game")
    op.create_index("ix_game_system_id", "game", ["system_id"])
    op.create_index("ix_game_special_event_id", "game", ["special_event_id"])
    op.create_index("ix_game_session_start", "game_session", ["start"])
    op.create_index("ix_game_viewer_user_id", "game_viewer", ["user_id"])


def downgrade():
    op.drop_index("ix_game_viewer_user_id", table_name="game_viewer")
    op.drop_index("ix_game_session_start", table_name="game_session")
    op.drop_index("ix_game_special_event_id", table_name="game")
    op.drop_index("ix_game_system_id", table_name="game")
    op.create_index("ix_game_gm_id", "game", ["gm_id"])
    op.drop_index("ix_game_gm_date", table_name="game")
    op.drop_index("ix_game_status_date", table_name="game")
