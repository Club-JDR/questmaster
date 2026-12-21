"""Take the Discord FAQ's draft into the help centre, as drafts for the admins to proofread

Revision ID: f6c4d2b8e1a9
Revises: e5b3c9a1d7f2
Create Date: 2026-12-20 23:30:00.000000

Once only: the admins then edit, publish and order the questions on /admin/aide/. Each starts
unpublished (nothing reaches Discord before they publish it). The downgrade removes only the
articles still holding a slug of this list.
"""

import re
import unicodedata
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "f6c4d2b8e1a9"
down_revision = "e5b3c9a1d7f2"
branch_labels = None
depends_on = None

GENERAL = "<#819522961836081162>"
RULES = "<#794248016944562258>"
IRL = "<#1071832335441481758>"
GM_ROLE = "<#836882792381939743>"
QM = "https://questmaster.club-jdr.fr"

DISCOVER = "Découvrir le jeu de rôle"
SERVER = "Le serveur"
PLAY = "Jouer sur le Club"
BEFORE = "Avant la partie"
OTHER = "Questions diverses"
ASSOCIATION = "L'association"

# slug, category, audience, title, summary, detail, other wordings, related, link, featured
FAQ = [
    (
        "debuter-en-jeu-de-role",
        DISCOVER,
        "all",
        "Je ne connais rien au jeu de rôle, par où je commence ?",
        "Inscrivez-vous à une annonce qui accueille les débutant·es : les MJ prennent le temps "
        "d'expliquer. Vous pouvez aussi assister à une partie en spectateur·ice.",
        f"""- Ce court article explique les grandes lignes du jeu de rôle (JDR) : https://www.ffjdr.org/
- Vous pouvez demander (gentiment) à un·e MJ d'assister à une partie en spectateur, sans jouer, pour voir comment elle se déroule.
- Vous pouvez vous inscrire à une annonce : la plupart accueillent volontiers les débutant·es, et les MJ prennent le temps d'expliquer. Sur QuestMaster, chaque annonce porte l'une de ces trois mentions : **Réservé aux débutants**, **Débutants bienvenus** ou **Interdit aux débutants**.
- Dans le forum agora-jdr, filtrez les posts avec le tag « débutants », et lisez notre post « Conseils pour les débutant·e·s ».
- Pour toute autre question, rendez-vous dans {GENERAL}.""",
        ["débutant", "débuter", "commencer", "première partie", "novice", "jamais joué"],
        ["one-shot-ou-campagne", "sigles-du-jeu-de-role"],
        None,
        True,
    ),
    (
        "one-shot-ou-campagne",
        DISCOVER,
        "all",
        "Quelle est la différence entre un one-shot (OS) et une campagne ?",
        "Un **one-shot** se joue en une ou quelques sessions, sans que les personnages évoluent. "
        "Une **campagne** est une suite de scénarios où ils progressent.",
        """Un **one-shot** est un scénario qui se joue en une ou quelques sessions. Il raconte une histoire courte, pendant laquelle les personnages n'évoluent généralement pas (pas de gain de niveau).

Une **campagne** est une suite de scénarios pendant laquelle les personnages évoluent (gain de niveau, d'expérience).

Pour débuter, mieux vaut commencer par des one-shots : ils permettent de découvrir plusieurs systèmes et univers.""",
        ["os", "one shot", "campagne", "différence", "durée d'une partie"],
        [],
        None,
        False,
    ),
    (
        "sigles-du-jeu-de-role",
        DISCOVER,
        "all",
        "C'est quoi tous ces sigles ? PJ, MJ, PNJ, OS… ?",
        "MJ : meneur·se de jeu. PJ : personnage joueur. PNJ : personnage non-joueur. OS : "
        "one-shot. Le détail donne les autres (BG, RP, HRP, VTT, prétiré).",
        """- **MJ** : meneur·se de jeu, ou maître du jeu.
- **PJ** : personnage joueur, incarné par l'un·e des joueur·ses du groupe.
- **PNJ** : personnage non-joueur, joué par le ou la MJ.
- **OS** : one-shot, un scénario court, sans évolution des personnages.
- **BG** : background, l'histoire d'un personnage (qui il est, d'où il vient, comment il a grandi…).
- **RP / HRP** : roleplay, quand on parle et agit en tant que son personnage ; hors-roleplay, quand on parle en tant que joueur·se.
- **VTT** : virtual tabletop, ou table virtuelle. Un site dédié au jeu de rôle (Foundry, Roll20, Let's Role…) pour lancer les dés, montrer des illustrations, jouer de la musique…
- **Prétiré** : un personnage déjà créé (caractéristiques, description, background).""",
        ["vocabulaire", "lexique", "abréviations", "mj", "pj", "pnj", "bg", "rp", "hrp", "vtt"],
        ["pretire"],
        None,
        False,
    ),
    (
        "systeme-et-univers",
        DISCOVER,
        "all",
        "Qu'est-ce qu'un système ? Qu'est-ce qu'un univers ?",
        "Un **système** est un ensemble de règles (Donjons & Dragons, l'Appel de Cthulhu). Un "
        "**univers** décrit le monde de la partie. Les deux sont indépendants.",
        """Un **système** est un ensemble de règles : faut-il lancer un dé pour réussir cette action ? Que se passe-t-il si je rate ? Donjons & Dragons, Chroniques Oubliées et l'Appel de Cthulhu sont des systèmes.

Un **univers** décrit le monde de la partie : les elfes et les nains existent-ils ? Quand et où se déroule l'histoire ? Les Royaumes Oubliés, les Terres d'Osguild et Laelith sont des univers.

Les deux sont indépendants : on peut jouer un même univers avec plusieurs systèmes, et plusieurs univers avec un même système.

Le site du Club présente quelques-uns des systèmes et univers joués chez nous :
- Les jeux : https://club-jdr.fr/jeux/
- Les univers : https://club-jdr.fr/univers/""",
        ["règles", "jeu", "monde", "setting"],
        [],
        "/systemes/",
        False,
    ),
    (
        "pretire",
        DISCOVER,
        "all",
        "C'est quoi un prétiré ?",
        "Un personnage déjà créé par le ou la MJ : vous le choisissez au lieu de créer le vôtre.",
        """Un « prétiré » est un personnage déjà créé : caractéristiques, compétences, description et background sont prêts.

Dans une partie avec prétirés, vous ne créez pas votre personnage : vous choisissez parmi ceux que le ou la MJ propose. Cela fait gagner du temps, évite une création parfois longue ou complexe pour les débutant·es, ou sert le scénario (liens entre les personnages, secrets, background particulier).""",
        ["personnage prêt", "pré-tiré", "fiche de personnage"],
        ["sigles-du-jeu-de-role"],
        None,
        False,
    ),
    (
        "ma-presentation",
        SERVER,
        "all",
        "Que dois-je mettre dans ma présentation ?",
        "Votre âge, votre expérience du jeu de rôle, comment vous êtes arrivé·e… **L'âge est le "
        "seul élément obligatoire** : nous protégeons les mineur·es.",
        """Votre âge, votre expérience du jeu de rôle, comment vous êtes arrivé·e sur le serveur… et tout ce qui vous semble utile.

**L'âge est le seul élément obligatoire** : nous avons des mesures particulières pour protéger les mineur·es.""",
        ["présentation", "se présenter", "âge", "arrivée", "nouveau"],
        [],
        None,
        False,
    ),
    (
        "couleurs-et-roles",
        SERVER,
        "all",
        "À quoi correspondent les couleurs et les rôles des membres ?",
        "Rouge : les admins. Jaune : l'équipe d'animation. Bleu : les MJ. Vert : les joueur·ses.",
        """- 🔴 **Rouge** : les administrateur·rices. Ils et elles gèrent le serveur et sa modération.
- 🟡 **Jaune** : l'équipe d'animation. Elle organise les évènements et accueille les nouveaux.
- 🔵 **Bleu** : les MJ. Les rouges et les jaunes peuvent aussi être MJ.
- 🟢 **Vert** : les joueur·ses.""",
        ["rôles", "couleur", "admin", "anim", "animation", "modérateur"],
        [],
        None,
        False,
    ),
    (
        "agora-et-forums",
        SERVER,
        "all",
        "C'est quoi l'agora et les forums ?",
        "L'**agora-jdr** rassemble les posts sur le jeu de rôle, l'**agora** le reste "
        "(cinéma, jeux vidéo, cuisine…). Filtrez par tags, et créez un post s'il n'existe pas.",
        """Le serveur utilise les forums de Discord.

- Dans la catégorie **GÉNÉRAL**, l'**agora-jdr** rassemble les posts sur le jeu de rôle, triables par tags (systèmes, VTT, art, conseils…).
- Dans la catégorie **HORS-JEU**, l'**agora** accueille tout le reste (cinéma, jeux vidéo, cuisine, lecture…).

Suivez les posts qui vous intéressent, ou créez-en un (après avoir vérifié qu'il n'existe pas déjà), sans oublier les bons tags.""",
        ["forum", "agora", "tags", "discuter"],
        [],
        None,
        False,
    ),
    (
        "salon-vocal",
        SERVER,
        "all",
        "Comment créer un salon vocal ?",
        "Rejoignez « Le Pub (Hors-Jeu) » pour discuter, ou « La Croisée des Chemins » pour "
        "jouer : un salon à votre nom est créé, et disparaît quand tout le monde l'a quitté.",
        """Il y a deux espaces vocaux :
- **Le Pub (Hors-Jeu)**, dans la catégorie Hors-Jeu, pour discuter de tout. Tout le monde peut y créer et rejoindre un salon.
- **La Croisée des Chemins**, dans la catégorie Les Vocaux de Parties, pour jouer. Chacun·e peut y créer un salon pour sa partie, mais on ne rejoint pas le salon d'un groupe en train de jouer.

Pour créer un salon, rejoignez « Le Pub (Hors-Jeu) » ou « La Croisée des Chemins » : un salon à votre nom est créé et vous y êtes déplacé·e. Il disparaît quand tout le monde l'a quitté.""",
        ["vocal", "voix", "pub", "croisée des chemins", "salon de jeu"],
        [],
        None,
        False,
    ),
    (
        "s-inscrire-a-une-partie",
        PLAY,
        "player",
        "Comment est-ce que je m'inscris à une partie ?",
        "Toutes les parties sont sur QuestMaster et dans le salon #annonces. Lisez l'annonce, "
        "puis cliquez sur **S'inscrire** : vous recevez le rôle et l'accès au salon de la partie.",
        """Toutes les parties sont annoncées dans le salon #annonces et sur QuestMaster : https://questmaster.club-jdr.fr/annonces/

Lisez bien l'annonce, puis cliquez sur **S'inscrire** sur sa fiche QuestMaster. Vous recevez le rôle de la partie et l'accès à son salon.

⚠️ En vous inscrivant, vous vous engagez à respecter les conditions de l'annonce : disponibilité aux dates indiquées, âge, demandes particulières du ou de la MJ… Ne vous inscrivez pas à toutes les annonces, pour que chacun·e puisse jouer.""",
        ["inscription", "s'inscrire", "rejoindre une partie", "participer", "jouer"],
        ["apres-l-inscription", "annonces-completes"],
        "/annonces/",
        True,
    ),
    (
        "apres-l-inscription",
        PLAY,
        "player",
        "Je me suis inscrit·e à une partie : et maintenant ?",
        "Allez dans le salon Discord de la partie : présentez-vous, lisez le message épinglé et "
        "suivez les consignes du ou de la MJ. Notez les sessions dans votre agenda.",
        """- **Le salon de la partie** apparaît dans Discord dès l'inscription. Le message épinglé reprend l'annonce.
- **Dites bonjour** au groupe et au ou à la MJ, et répondez à ses questions (disponibilités, envies, personnage).
- **La session 0**, souvent proposée, présente les règles et l'univers et sert à créer les personnages : pas besoin de préparer quoi que ce soit avant.
- **Les sessions** sont annoncées dans le salon et sur la page de la partie ; ajoutez-les à votre agenda depuis QuestMaster.
- **Un empêchement ?** Prévenez le plus tôt possible dans le salon de la partie.

Vous vous êtes engagé·e envers le groupe : si vous ne pouvez plus jouer, dites-le au ou à la MJ, qui vous retirera de la partie.""",
        ["après l'inscription", "inscrit", "salon de la partie", "et maintenant", "session 0"],
        ["etre-absent-ou-en-retard", "avant-de-jouer", "calendrier"],
        None,
        True,
    ),
    (
        "etre-absent-ou-en-retard",
        PLAY,
        "player",
        "Je serai absent·e ou en retard à une session : que faire ?",
        "Prévenez le plus tôt possible dans le salon de la partie : toute la table est au "
        "courant. Une absence sans prévenir peut être signalée aux admins.",
        """Un empêchement arrive à tout le monde. Ce qui compte, c'est de prévenir :

- **dès que vous le savez**, dans le salon Discord de la partie, pour que le ou la MJ et le groupe s'organisent (décaler la session, jouer sans vous…) ;
- pour un **retard**, donnez une heure d'arrivée si vous pouvez.

Une absence **sans prévenir** pénalise toute la table : le ou la MJ peut la signaler aux admins dès la première fois. Si vous ne pouvez plus suivre la partie, demandez au ou à la MJ de vous retirer : une place se libère pour quelqu'un d'autre.""",
        ["absence", "absent", "retard", "empêchement", "excuser", "rater une session", "annuler"],
        ["joueur-absent"],
        None,
        False,
    ),
    (
        "joueur-absent",
        PLAY,
        "gm",
        "Un·e joueur·euse est absent·e ou en retard : que faire ?",
        "Demandez-lui d'abord ce qui se passe. Sans réponse, ou sans excuse valable, signalez-le "
        "avec `/signaler` (ou le bouton « Signaler ») dès la première absence.",
        """1. **Écrivez-lui**, dans le salon de la partie ou en message privé : un imprévu est vite arrivé.
2. **Sans réponse, ou sans excuse valable**, faites un signalement dès la première absence : la commande `/signaler` dans le salon de la partie (motif « Absence sans prévenir », avec la personne et la session concernées), ou le bouton **Signaler** de la page de la partie sur QuestMaster.
3. **Les admins décident de la suite** : rappel, avertissement… Vous n'avez pas à sanctionner vous-même.

Si la personne ne peut plus suivre la partie, vous pouvez la retirer de la liste des joueur·euses (« × » puis confirmer) pour libérer sa place.""",
        ["absent", "absence", "lapin", "no-show", "joueur pas venu", "retard", "ghost"],
        ["etre-absent-ou-en-retard", "gerer-les-joueurs"],
        None,
        False,
    ),
    (
        "installer-quelque-chose",
        PLAY,
        "player",
        "Est-ce que je dois installer quelque chose pour jouer ?",
        "Non, tout se fait dans le navigateur. Le ou la MJ vous dira quelle table virtuelle est "
        "utilisée ; le compte y est toujours gratuit pour les joueur·ses.",
        """Non, tout se fait dans le navigateur. Une fois inscrit·e, le ou la MJ vous dira quelle table virtuelle est utilisée (Foundry, Roll20, Let's Role…). Il faut parfois y créer un compte, toujours gratuit pour les joueur·ses.

Sur le Club, **un·e MJ n'a pas le droit de demander une participation financière** pour jouer.""",
        ["installer", "logiciel", "vtt", "foundry", "roll20", "payer", "gratuit"],
        ["materiel-pour-jouer"],
        None,
        False,
    ),
    (
        "souci-avec-questmaster",
        PLAY,
        "all",
        "J'ai un souci avec QuestMaster ou une idée d'amélioration, que faire ?",
        "Cherchez d'abord dans cette aide. Un bug ou une idée : signalez-le dans le fil "
        "QuestMaster, ou ouvrez une issue sur la page du projet.",
        f"""- **L'aide** : le centre d'aide de QuestMaster ({QM}/aide/) explique chaque page, avec des visites guidées. La liste des commandes Discord : {QM}/aide/commandes-discord/
- **Un bug ou une idée** : signalez-le dans le fil dédié à QuestMaster, ou ouvrez une issue sur la page du projet : https://github.com/Club-JDR/questmaster/issues
- Les nouveautés et les correctifs sont annoncés dans le fil QuestMaster.""",
        ["bug", "erreur", "questmaster", "idée", "suggestion", "amélioration", "issue"],
        [],
        None,
        False,
    ),
    (
        "signaler-un-probleme-au-club",
        PLAY,
        "all",
        "Comment signaler un problème pendant une partie ou sur le serveur ?",
        "Utilisez `/signaler` sur Discord, ou le bouton **Signaler** de la page de la partie : "
        "votre message va aux admins, et à eux seuls, avec votre nom.",
        f"""Utilisez la commande `/signaler` : votre message est envoyé aux admins, et à eux seuls. Dans le salon d'une partie, il est rattaché à la partie (réservé à ses joueur·ses et à son ou sa MJ). Le bouton **Signaler** de la fiche de la partie sur QuestMaster fait la même chose.

Le règlement du serveur : {RULES}""",
        ["signaler", "signalement", "plainte", "harcèlement", "modération", "règlement"],
        ["joueur-absent"],
        None,
        False,
    ),
    (
        "avant-de-jouer",
        BEFORE,
        "player",
        "Dois-je apprendre les règles, l'univers ou créer mon personnage avant de jouer ?",
        "Non. Le plus souvent, une **session 0** présente les règles et l'univers et sert à "
        "créer les personnages. Posez vos questions au ou à la MJ.",
        """Non. De très nombreux systèmes sont joués sur le serveur : inutile d'en apprendre un sans savoir si vous y jouerez.

Ne créez pas non plus votre personnage à l'avance : vous ne connaissez ni le système ni l'univers. Un capitaine de navire maître de la magie de l'eau n'aura pas grand intérêt dans un désert couvert de sable !

Le plus souvent, le ou la MJ propose une **session 0** avant la partie : on y présente les règles et l'univers, et on y crée les personnages. Le ou la MJ est responsable de sa table : c'est à lui ou elle qu'il faut poser vos questions sur la partie.""",
        ["préparer", "règles", "créer son personnage", "session 0", "apprendre"],
        ["apres-l-inscription"],
        None,
        False,
    ),
    (
        "materiel-pour-jouer",
        BEFORE,
        "player",
        "Quel matériel dois-je avoir pour jouer ?",
        "Un ordinateur et un micro. La webcam n'est pas nécessaire ; le téléphone et la tablette "
        "conviennent rarement.",
        """Un ordinateur et un micro. La webcam n'est pas nécessaire.

Il est très rarement possible de jouer sur téléphone, et toutes les tables virtuelles ne fonctionnent pas sur tablette. Dans le doute, demandez à votre MJ.""",
        ["matériel", "ordinateur", "micro", "webcam", "téléphone", "tablette"],
        ["micro-terrible"],
        None,
        False,
    ),
    (
        "micro-terrible",
        BEFORE,
        "player",
        "Mon micro est terrible, au secours, que dois-je faire ?",
        "Suivez les conseils de notre article sur le réglage de l'audio avant une session.",
        """Suivez les conseils de cet article : https://club-jdr.fr/actualites/regler-son-audio-avant-une-session-en-ligne/""",
        ["micro", "son", "audio", "écho", "bruit"],
        ["materiel-pour-jouer"],
        None,
        False,
    ),
    (
        "annonces-completes",
        OTHER,
        "player",
        "Toutes les annonces sont complètes ! Que dois-je faire ?",
        "Prenez votre mal en patience : de nouvelles annonces arrivent régulièrement. Enregistrez "
        "une recherche sur QuestMaster pour les retrouver vite.",
        """Le nombre de MJ est limité, et il est parfois difficile de proposer assez de parties pour tous les joueur·ses du serveur. Il faut donc prendre son mal en patience : de nouvelles annonces arrivent régulièrement dans #annonces et sur QuestMaster.

En attendant, vous pouvez suivre une partie en spectateur·ice, quand le ou la MJ l'accepte.""",
        ["complet", "complète", "plus de place", "aucune partie", "liste d'attente"],
        ["s-inscrire-a-une-partie", "enregistrer-une-recherche", "suivre-une-partie"],
        "/annonces/",
        False,
    ),
    (
        "rencontres-irl",
        OTHER,
        "all",
        "Et sinon, vous faites des IRL ?",
        "Eh oui, il arrive que des membres se rencontrent en vrai ! Organisez-vous dans le forum "
        "des rencontres, avec les tags de régions.",
        f"""Eh oui, il arrive que des membres se rencontrent en vrai ! Organisez-vous dans le forum {IRL}, en filtrant avec les tags de régions.""",
        ["irl", "rencontre", "en vrai", "physique", "région"],
        [],
        None,
        False,
    ),
    (
        "devenir-mj",
        OTHER,
        "all",
        "J'ai envie de devenir MJ sur le Club. Que dois-je faire ?",
        "Demandez le rôle de MJ avec la commande `/role-mj` sur Discord. Il donne accès aux "
        "salons des MJ et à la création d'annonces sur QuestMaster.",
        f"""Si vous êtes motivé·e, tapez la commande `/role-mj` sur Discord, ou demandez le rôle dans {GM_ROLE}. Selon le réglage du Club, vous le recevez tout de suite, ou un·e admin ou un·e anim vous l'accorde.

Ce rôle donne accès aux salons d'organisation des parties et d'échange entre MJ, et à la création d'annonces sur QuestMaster.""",
        ["mj", "meneur", "maître du jeu", "rôle mj", "mener une partie", "/role-mj"],
        [],
        None,
        True,
    ),
    (
        "le-club-est-une-association",
        ASSOCIATION,
        "all",
        "Le Club JDR est une association ?",
        "Oui : depuis le 22/12/2022, le Club JDR est une association loi 1901, pour la pratique "
        "et la promotion du jeu de rôle à travers les outils numériques.",
        """Oui : depuis le 22/12/2022, le Club JDR est une association loi 1901. Son objet : la pratique, la promotion et la valorisation du jeu de rôle à travers les outils numériques, la création et la vente de contenu, et l'organisation d'évènements autour de cette pratique.""",
        ["association", "loi 1901", "asso", "statuts"],
        ["pourquoi-une-association"],
        None,
        False,
    ),
    (
        "pourquoi-une-association",
        ASSOCIATION,
        "all",
        "Pourquoi une association ? Comment est-elle financée ?",
        "Pour donner au Club une existence juridique et un budget (instances Foundry, "
        "partenariats, concours). Elle vit des cotisations et des dons.",
        """L'association donne au Club une existence juridique et un budget, pour mener des projets : héberger des instances Foundry pour nos MJ, monter des partenariats, organiser des concours…

Elle est financée par les cotisations et les dons. Le montant de la cotisation est décidé chaque année en assemblée générale : voir la page d'adhésion pour le montant.""",
        ["financement", "budget", "dons", "cotisation", "argent"],
        ["pourquoi-adherer"],
        None,
        False,
    ),
    (
        "pourquoi-adherer",
        ASSOCIATION,
        "all",
        "Pourquoi adhérer ?",
        "Pour participer à l'assemblée générale et élire le CA, et profiter de petits avantages. "
        "L'adhésion n'est pas nécessaire pour jouer, et ne donne pas de priorité.",
        """Les adhérent·es participent à l'assemblée générale annuelle et élisent le Comité d'Administration (CA), dont le mandat dure trois ans. Ils et elles bénéficient aussi de petits avantages avec nos partenaires, et peuvent être sollicité·es pour certains projets et évènements.

⚠️ L'adhésion n'est **pas nécessaire** pour discuter, jouer ou mener des parties sur le serveur, et ne donne **pas de priorité** pour s'inscrire aux parties.""",
        ["adhérer", "adhésion", "avantages", "assemblée générale", "ca"],
        ["comment-adherer"],
        None,
        False,
    ),
    (
        "comment-adherer",
        ASSOCIATION,
        "all",
        "Comment adhérer ?",
        "Sur QuestMaster, page **Adhérer**, avec votre compte Discord : il faut avoir joué une "
        "partie, n'avoir eu aucun avertissement depuis 6 mois et accepter le règlement intérieur.",
        f"""Directement sur QuestMaster, avec votre compte Discord : {QM}/adherer/

Pour adhérer, il faut :
- avoir joué au moins une partie sur le serveur ;
- n'avoir reçu aucun avertissement (ni sanction plus lourde) ces 6 derniers mois ;
- accepter le règlement intérieur de l'association.

Le paiement se fait sur HelloAsso, avec un don facultatif. Le montant de la cotisation est décidé chaque année en assemblée générale : voir la page d'adhésion pour le montant. Une fois le paiement confirmé, vous recevez le rôle Adhérent·es de l'année.

L'adhésion vaut pour l'année civile. Le rôle est gardé jusqu'à fin janvier pour laisser le temps de renouveler.""",
        ["adhérer", "adhésion", "cotisation", "helloasso", "payer", "membre"],
        ["pourquoi-adherer"],
        "/adherer/",
        False,
    ),
]

_MARKS = re.compile(r"[*_`#>|~\[\]()]")
_URL = re.compile(r"https?://\S+|<#\d+>|<@&?\d+>")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def _plain(*texts: str) -> str:
    """What the search reads: as ``core.utils.help_text.search_text`` on 2026-12-20."""
    joined = " ".join(texts)
    text = _MARKS.sub(" ", _URL.sub(" ", _LINK.sub(r"\1", joined))).replace("’", "'")
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(text.casefold().split())


def upgrade():
    texts = ("slug", "source", "title", "summary", "body_md", "category", "audience", "link_path")
    table = sa.table(
        "help_article",
        *(sa.column(name, sa.String) for name in texts),
        *(sa.column(name, sa.JSON) for name in ("related", "wordings")),
        *(sa.column(name, sa.Boolean) for name in ("featured", "published", "discord")),
        sa.column("position", sa.Integer),
        sa.column("search_main", sa.Text),
        sa.column("search_text", sa.Text),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    taken = {row[0] for row in op.get_bind().execute(sa.text("SELECT slug FROM help_article"))}
    now = datetime.now(timezone.utc)
    rows = []
    for position, entry in enumerate(FAQ):
        slug, category, audience, title, summary, body, wordings, related, link, featured = entry
        if slug in taken:
            continue
        rows.append(
            {
                "slug": slug,
                "source": "faq",
                "title": title,
                "summary": summary,
                "body_md": body,
                "category": category,
                "audience": audience,
                "link_path": link,
                "related": related,
                "wordings": wordings,
                "featured": featured,
                "position": position,
                "published": False,
                "discord": True,
                "search_main": _plain(title, *wordings),
                "search_text": _plain(summary, body, category),
                "updated_at": now,
            }
        )
    if rows:
        op.bulk_insert(table, rows)


def downgrade():
    op.get_bind().execute(
        sa.text("DELETE FROM help_article WHERE source = 'faq' AND slug = ANY(:slugs)"),
        {"slugs": [entry[0] for entry in FAQ]},
    )
