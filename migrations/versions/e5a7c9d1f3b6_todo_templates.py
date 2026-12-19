"""Admin todo: task templates (subtasks of the common requests) and a task's own button

Revision ID: e5a7c9d1f3b6
Revises: d1f4b6c8e3a5
Create Date: 2026-12-19 18:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "e5a7c9d1f3b6"
down_revision = "d1f4b6c8e3a5"
branch_labels = None
depends_on = None

# Two to start with; the admins change them on /admin/todo/modeles/.
_TEMPLATES = [
    {
        "name": "Demande de système",
        "origins": ["message"],
        "keywords": ["système", "ajouter + jeu", "ajouter + QM", "ajouter + Questmaster"],
        "steps": ["Vérifier que le système n'existe pas déjà", "Créer le système"],
        "button_label": "Créer le système",
        "button_url": "/admin/systems/new?tache={tache}",
    },
    {
        "name": "Signalement d'une personne",
        "origins": ["report_person"],
        "keywords": [],
        "steps": [
            "Ouvrir un post de modération",
            "Contacter les témoins",
            "Décider s'il y a sanction ou non",
            "Appliquer la sanction, si besoin",
        ],
        "button_label": "Sanctionner",
        "button_url": "/admin/infractions/user/{personne}",
    },
]


def upgrade():
    op.add_column("todo", sa.Column("button", sa.JSON(), nullable=True))
    table = op.create_table(
        "todo_template",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False, unique=True),
        sa.Column("origins", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("keywords", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("steps", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("button_label", sa.String(), nullable=True),
        sa.Column("button_url", sa.String(), nullable=True),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.create_table(
        "todo_picture",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "todo_id",
            sa.Integer(),
            sa.ForeignKey("todo.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("url", sa.String(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=True),
        sa.Column("preview", sa.LargeBinary(), nullable=True),
    )
    op.create_index("ix_todo_picture_todo_id", "todo_picture", ["todo_id"])
    op.bulk_insert(table, _TEMPLATES)


def downgrade():
    op.drop_table("todo_picture")
    op.drop_table("todo_template")
    op.drop_column("todo", "button")
