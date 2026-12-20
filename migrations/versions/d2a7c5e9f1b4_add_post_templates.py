"""Add the news articles' templates, and their announcement on Discord

Revision ID: d2a7c5e9f1b4
Revises: c8f4b1d7e6a3
Create Date: 2026-12-20 22:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "d2a7c5e9f1b4"
down_revision = "c8f4b1d7e6a3"
branch_labels = None
depends_on = None

# The monthly news, to start with; the editors change it on /admin/site/templates/.
_MONTHLY_BODY = """\
Retour sur le jeu de rôle en {mois} {annee} au Club JDR : les temps forts, les parties jouées et les chiffres du mois.

## Les temps forts

À compléter à la relecture.

## Les parties de jeu de rôle en {mois} {annee}

{parties_du_mois}

## Les événements

{evenements}

## Les chiffres du mois

{chiffres_du_mois}

Vous avez manqué un épisode ? Retrouvez [toutes les actualités du club](/actualites/)."""
_MONTHLY = {
    "name": "Actualités du mois",
    "title": "Jeu de rôle en {mois} {annee} : les actualités du club",
    "excerpt": (
        "Les animations, les parties jouées et les chiffres du jeu de rôle en {mois} {annee} au "
        "Club JDR."
    ),
    "body_md": _MONTHLY_BODY,
    "seo_title": "Jeu de rôle en {mois} {annee} – Actualités",
    "meta_description": (
        "Retrouvez les actualités du jeu de rôle en {mois} {annee} au Club JDR. Découvrez les "
        "animations, les parties jouées et les chiffres du mois."
    ),
    "focus_keyphrase": "jeu de rôle en {mois} {annee}",
    "announce": True,
    "monthly": True,
}


def _image(name):
    """A nullable reference to an image, emptied when it is deleted."""
    return sa.Column(
        name, sa.Integer(), sa.ForeignKey("media.id", ondelete="SET NULL"), nullable=True
    )


def upgrade():
    table = op.create_table(
        "post_template",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False, unique=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=True),
        sa.Column("body_md", sa.Text(), server_default="", nullable=False),
        _image("cover_media_id"),
        sa.Column("seo_title", sa.String(), nullable=True),
        sa.Column("meta_description", sa.String(), nullable=True),
        sa.Column("focus_keyphrase", sa.String(), nullable=True),
        _image("og_image_media_id"),
        sa.Column("announce", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("monthly", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.bulk_insert(table, [_MONTHLY])
    op.add_column(
        "post", sa.Column("announce", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.add_column("post", sa.Column("announce_channel_id", sa.String(), nullable=True))
    op.add_column("post", sa.Column("announced_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("post", "announced_at")
    op.drop_column("post", "announce_channel_id")
    op.drop_column("post", "announce")
    op.drop_table("post_template")
