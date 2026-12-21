"""Take the club's rules into QuestMaster, as a draft for the admins to proofread and publish

Revision ID: b8d4f1a6c2e7
Revises: a7c3e9b5d1f4
Create Date: 2026-12-21 10:05:00.000000

Once only: the rules as the Discord channel shows them on 2026-12-21, article 7 rewritten with
``/signaler`` in place of ``!alerte``, with the short versions drafted for the channel. Nothing is
published: no version, so neither the page nor the channel shows them before the admins do. The
downgrade removes the articles of a document still unpublished.
"""

from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "b8d4f1a6c2e7"
down_revision = "a7c3e9b5d1f4"
branch_labels = None
depends_on = None

# document, emoji, title, short version, full text
RULES = [
    (
        "general",
        "🚪",
        "Arrivée et présentation",
        "Présentez-vous dans #👋︱accueil en indiquant au minimum **votre âge**. Un admin vous ouvre "
        "ensuite l'accès au serveur. Profil Discord correct exigé : ni insultes, ni termes "
        "inappropriés.",
        """Présentez-vous dans le canal #👋︱accueil après avoir rejoint le serveur et lu ce règlement qui vous explique nos règles mais aussi notre fonctionnement. Après vérification manuelle, on vous donnera accès au reste du serveur.

Cette présentation est libre dans sa forme mais devra contenir au minimum **votre âge** pour des raisons de protection des mineurs.

⚠️ Les avatars, pseudos, tags, pronoms et bios Discord ne doivent pas comporter d'insultes, de termes inappropriés à un public mineur ou toute autre expression que nous considérerons de mauvais goût. L'accès au serveur Discord ne sera pas octroyé le cas échéant.""",
    ),
    (
        "general",
        "🔞",
        "Âge minimum et protection des mineurs",
        "",
        """Conformément aux conditions d'utilisation de Discord, l'âge légal minimum est fixé à **15 ans**. Toute personne en dessous de cet âge ne pourra être admise sur le serveur et fera l'objet d'une exclusion automatique le temps d'atteindre l'âge requis.""",
    ),
    (
        "general",
        "😇",
        "Comportement",
        "Respect, tolérance et bienveillance. Insultes, racisme, sexisme, LGBT-phobie, handiphobie "
        "et tout comportement contraire à ces principes sont **interdits**. En jeu, respectez les "
        "limites des autres.",
        """Restez respectueux, tolérant et bienveillant envers les autres membres de la communauté. Les comportements inappropriés et/ou contraires à ces principes (incluant insultes, racisme, sexisme, LGBT-phobie, handiphobie…) sont interdits.

En jeu, respectez les limites des autres joueurs (inconfort, peur, timidité…) et ne les empêchez pas de jouer en dénigrant ou contrant leurs actions.""",
    ),
    (
        "general",
        "🎲",
        "Participation à des sessions de JdR",
        "S'inscrire, c'est **s'engager** à respecter les conditions de l'annonce. Écrivez dans le "
        "salon de la partie juste après. Les annonces de parties externes au serveur ne sont pas "
        "autorisées.",
        """Les annonces pour des parties externes au serveur ne sont pas autorisées sur le Club JDR.

S'inscrire à une annonce vaut pour une inscription et un engagement à respecter toutes les conditions imposées par l'annonce (disponibilité, âge, demande spéciale du MJ...).

Annoncez-vous systématiquement par un message dans le salon d'organisation de la partie après vous être inscrit.""",
    ),
    (
        "general",
        "⏲️",
        "Ponctualité et engagement",
        "",
        """Soyez ponctuels et prévenez votre MJ au plus tôt pour tout retard ou imprévu.

Ne prenez pas d'engagement que vous ne pouvez pas tenir. Les absences injustifiées seront systématiquement sanctionnées.""",
    ),
    (
        "general",
        "💬",
        "Contenu",
        "Pas de langage SMS, de spam ni de troll en public. Respectez le thème de chaque salon. "
        "Évitez les messages politiques ou militants.",
        """Évitez d'utiliser un "langage SMS", de spammer ou de troller en public (les trolls sont tolérés dans les salons privés dans la mesure du raisonnable).

Chaque salon a son thème, merci de le respecter en postant du contenu approprié (ex : pas de memes dans #parlons-jdr, etc…).

Notre serveur est un espace de jeu et de discussions autour de notre loisir commun. Afin d'éviter toute dérive, merci d'éviter les messages politiques ou militants sur notre serveur.""",
    ),
    (
        "general",
        "📨",
        "Contact avec les Admins",
        "Urgence : @Admins ou `/signaler`. Problème sur une partie : `/signaler` dans son salon ou "
        "le bouton « Signaler » de sa page sur QuestMaster. Sujet personnel : message privé à un "
        "Admin. Répondez aux Admins qui vous contactent.",
        """- **En cas d'urgence** (compte piraté, liens dangereux, incivilités…), mentionnez @Admins, ou utilisez la commande `/signaler` : seuls les admins voient votre message, avec votre nom.
- **Pour les situations personnelles** (harcèlement, comportement inapproprié, sujets privés), vous pouvez contacter un Admin par message privé.
- **Pour remonter un comportement inapproprié relatif à une partie spécifique**, utilisez `/signaler` dans le salon de la partie, ou le bouton « Signaler » de sa page sur QuestMaster, que vous soyez joueur ou MJ.
- **Pour tout autre problème ou question** ne relevant des points cités, posez vos questions dans les salons de discussion, tout membre du Club peut vous répondre et vous aider !

Si un Admin vous contacte sur le Club ou par message privé, apportez-lui une réponse dans les meilleurs délais.""",
    ),
    (
        "general",
        "💸",
        "Gratuité des parties",
        "Il est **strictement interdit** de demander de l'argent pour accéder à une partie, quels "
        "que soient la raison, le prix ou le bénéficiaire.",
        """Il est strictement interdit de demander une participation financière afin d'accéder à une partie sur le Club, quelle qu'en soit la raison, le prix, ou le bénéficiaire.

Cela concerne entre autres : une rémunération du MJ, le paiement d'une table virtuelle, l'achat d'outils ou de contenus tierces.""",
    ),
    (
        "general",
        "💎",
        "Publicité",
        "Promotion de contenu JDR dans #trouvailles seulement : un message par projet, en précisant "
        "votre lien avec lui, et les réactions dans un fil. Même règle pour les sondages "
        "commerciaux. Nous pouvons modérer ces messages.",
        """La promotion de contenu lié au JDR payant (ou gratuit) doit se faire dans le salon #trouvailles de la façon suivante :
- Un seul message par projet.
- L'auteur·ice du message doit être transparent et préciser s'iel a un parti dans le projet (iel en est l'auteur·ice ou y a contribué d'une quelconque manière).
- Toute question, interrogation ou réaction au message doit être postée dans un fil découlant du message de promotion.

Nous nous réservons le droit de modérer ces messages si nous jugeons que le projet n'est pas adapté, présente un risque pour nos membres, ou est fait de manière opportuniste par quelqu'un ayant uniquement rejoint le serveur dans ce but.

Les sondages à visée commerciale sont soumis aux mêmes règles.

Nous souhaitons également entretenir une relation privilégiée avec les acteur·ices du milieu, qu'iels soient auteur·ices, éditeur·ices, artistes ou autres. Dans cette optique, nous sommes ouverts à des partenariats. Si vous êtes intéressés, n'hésitez pas à nous le faire savoir, nous serions ravis d'échanger avec vous pour avoir une relation gagnant/gagnant.""",
    ),
    (
        "gm",
        "🎭",
        "Responsabilités",
        "",
        """Le/la MJ est responsable de la gestion de sa table et de ses joueur·euses. Il/elle veille à ce que ses parties se déroulent dans le respect du règlement général du serveur.

En cas de problème de communication, de conflit ou de comportement inapproprié, le/la MJ peut solliciter les admins (Cf. article MJ2).""",
    ),
    (
        "gm",
        "📨",
        "Communication avec l'équipe d'administration",
        "Problème sur une annonce ou incident : bouton **Signaler** sur QuestMaster. Questions : "
        "#mj-organisation. Pas de MP ni de mention @Admins pour la gestion courante. Répondez aux "
        "admins qui vous sollicitent.",
        """Afin de regrouper les demandes et permettre à n'importe quel admin disponible/apte de traiter le problème rapidement, merci d'utiliser exclusivement ces canaux :
- **Problème organisationnel sur une annonce** (date, changement de nom, etc.) : utilisez le bouton Signaler sur QuestMaster.
- **Remonter un incident** (problèmes de communication avec des joueur·euses, demande de médiation, etc.) : utilisez le bouton Signaler sur QuestMaster. En cas d'urgence, vous pouvez MP un/une admin.
- **Questions & aide** (en dehors d'une annonce spécifique) : rendez-vous dans le salon #mj-organisation.

Si besoin, l'admin se chargera lui-même d'ouvrir une discussion par MP.

**Important** : les admins ne doivent pas être sollicités par MP ou avec la mention @Admins pour des demandes de gestion courante. Le/la MJ doit également répondre aux sollicitations des admins dans les salons de partie ou par MP.""",
    ),
    (
        "gm",
        "📅",
        "Référencement des parties",
        "",
        """Toute session de jeu de rôle (one-shot ou campagne) doit être impérativement référencée dans QuestMaster !

L'ajout d'une session dans QuestMaster alerte les joueur·euses instantanément dans le salon dédié à la partie.""",
    ),
    (
        "gm",
        "🚫",
        "Annonces extérieures",
        "",
        """Les annonces pour des parties organisées en dehors du serveur sont strictement interdites.

Toute annonce publiée sur QuestMaster doit être jouée et organisée sur le serveur Discord ClubJDR.""",
    ),
    (
        "gm",
        "⏳",
        "Gestion des salons et annonces",
        "Un salon sans session depuis **3 mois** ou sans message depuis **1 mois** peut être fermé. "
        "Annonces ouvertes au plus **1 mois** à l'avance. **5 tables** à la fois au maximum, de "
        "préférence.",
        """Discord limite le nombre de rôles et de salons sur un serveur. Afin de préserver le bon fonctionnement du serveur, les règles suivantes s'appliquent :
- Les salons sans session jouée depuis plus de **3 mois**, ou sans message posté depuis **1 mois**, pourront être fermés par les admins pour éviter de pénaliser les autres en atteignant la limite.
- Les annonces de parties ne doivent pas être ouvertes plus d'**1 mois** à l'avance.
- Chaque MJ est invité à se limiter à **5 tables** simultanément afin de laisser de la place à tout le monde.""",
    ),
    (
        "gm",
        "🎬",
        "Streaming/Rediffusion de parties",
        "Diffusion ou enregistrement : indiquez-le dans l'annonce avec ce qui sera diffusé, puis "
        "prévenez le groupe par écrit et de vive voix. Ne diffusez pas les échanges hors de votre "
        "salon de partie sans l'accord de tous.",
        """Si vous souhaitez diffuser en direct ou rediffuser des parties jouées sur le ClubJDR, vous devez :
- Indiquer dans l'annonce de votre partie si elle sera diffusée en direct, ou enregistrée et mise en ligne. Et préciser les éléments qui seront diffusés : audio, cam, table de jeu, chat en jeu, salon écrit Discord, etc.
- Après constitution du groupe, avertir à nouveau vos joueur·euses en les mentionnant par écrit, et de vive voix avant la première session, pour assurer qu'ils aient reçu l'information.
- Éviter de diffuser des discussions ayant lieu sur le serveur Discord en dehors de votre salon de partie, à moins que vous n'obteniez l'accord de l'intégralité des personnes concernées.""",
    ),
    (
        "gm",
        "🗃️",
        "Archivage des parties",
        "",
        """L'archivage d'une partie dans QuestMaster ne doit être effectué que lorsque la partie est :
- ✅ Terminée (toutes les sessions ont été jouées)
- ❌ Officiellement annulée

En cas de doute (campagne en pause, report prolongé, etc), n'hésitez pas à nous demander dans #mj-organisation avant toute action.""",
    ),
]


def upgrade():
    table = sa.table(
        "rule_article",
        *(
            sa.column(name, sa.String)
            for name in ("document", "emoji", "title", "summary", "body_md")
        ),
        sa.column("position", sa.Integer),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    bind = op.get_bind()
    started = {row[0] for row in bind.execute(sa.text("SELECT DISTINCT document FROM rule_article"))}
    now = datetime.now(timezone.utc)
    positions: dict[str, int] = {}
    rows = []
    for document, emoji, title, summary, body in RULES:
        position = positions.get(document, 0)
        positions[document] = position + 1
        if document in started:  # written by hand already: left as it is
            continue
        rows.append(
            {
                "document": document,
                "emoji": emoji,
                "title": title,
                "summary": summary,
                "body_md": body,
                "position": position,
                "updated_at": now,
            }
        )
    if rows:
        op.bulk_insert(table, rows)


def downgrade():
    op.get_bind().execute(
        sa.text(
            "DELETE FROM rule_article WHERE document NOT IN (SELECT document FROM rule_version)"
        )
    )
