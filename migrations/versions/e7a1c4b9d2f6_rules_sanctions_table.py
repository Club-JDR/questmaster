"""The sanctions table: under each article, its breaches and their successive sanctions

An infraction may name the breach as well as the article. The club's table (an image until now)
goes into the draft, under the articles the migration ``b8d4f1a6c2e7`` imported (found by their
title; an article renamed since is left alone): the admins publish it with the rules.

Revision ID: e7a1c4b9d2f6
Revises: d4f8b3c6e1a2
Create Date: 2026-12-21 21:00:00.000000

"""

import json
import secrets

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "e7a1c4b9d2f6"
down_revision = "d4f8b3c6e1a2"
branch_labels = None
depends_on = None

R, W, ROLE, KICK, BAN = "reminder", "warning", "role", "kick", "ban"

# document, article title: (breach, its sanctions: level, or (level, detail))
TABLE = {
    ("general", "Arrivée et présentation"): [
        ("Présentation sans âge", [R, KICK]),
        (
            "Photo de profil, profil Discord ou phrase de présentation non conforme",
            [(R, "et demande de modification"), KICK],
        ),
    ],
    ("general", "Âge minimum et protection des mineurs"): [
        ("Âge inférieur à celui du règlement", [KICK]),
    ],
    ("general", "Comportement"): [
        ("Manque de respect, de tolérance et de bienveillance", [R, W, W, BAN]),
        ("Comportement inapproprié (insultes, racisme…) non répété", [W, BAN]),
        ("Comportement inapproprié (insultes, racisme…) flagrant", [BAN]),
        ("Débat houleux et polémique", [R, W, W, BAN]),
    ],
    ("general", "Participation à des sessions de JdR"): [
        (
            "Inscription à une annonce indiquée complète, absence de présentation dans le salon",
            [W, (ROLE, "+ avertissement"), BAN],
        ),
    ],
    ("general", "Ponctualité et engagement"): [
        ("Absence injustifiée", [W, (ROLE, "+ avertissement"), BAN]),
    ],
    ("general", "Contenu"): [
        ("Non-respect du contenu du salon", [R, W, W, BAN]),
        ("Troll (voir la sanction du manque de respect…)", [R, W, W, BAN]),
        ("Contenu 18+ dans les salons publics", [W, BAN]),
    ],
    ("general", "Contact avec les Admins"): [
        ("Sollicitation des admins non appropriée", [R, W, W, BAN]),
        ("Absence de réponse à la demande d'un admin", [W, W, BAN]),
    ],
    ("general", "Gratuité des parties"): [
        ("Tentative de rémunération de partie", [BAN]),
    ],
    ("general", "Publicité"): [
        ("Spam (bot)", [BAN]),
    ],
    ("gm", "Annonces extérieures"): [
        ("Mise en place de parties externes au serveur", [W, BAN]),
    ],
}


def _breaches(rows: list) -> str:
    """The rows of an article as its ``breaches`` column holds them."""
    return json.dumps(
        [
            {
                "id": secrets.token_hex(4),
                "label": label,
                "steps": [
                    {"level": step, "detail": ""}
                    if isinstance(step, str)
                    else {"level": step[0], "detail": step[1]}
                    for step in steps
                ],
            }
            for label, steps in rows
        ],
        ensure_ascii=False,
    )


def upgrade():
    op.add_column(
        "rule_article",
        sa.Column("breaches", sa.JSON(), server_default="[]", nullable=False),
    )
    op.add_column("infraction", sa.Column("rule_breach_id", sa.String(16), nullable=True))
    bind = op.get_bind()
    for (document, title), rows in TABLE.items():
        bind.execute(
            sa.text(
                "UPDATE rule_article SET breaches = CAST(:breaches AS JSON) "
                "WHERE document = :document AND title = :title"
            ),
            {"breaches": _breaches(rows), "document": document, "title": title},
        )


def downgrade():
    op.drop_column("infraction", "rule_breach_id")
    op.drop_column("rule_article", "breaches")
