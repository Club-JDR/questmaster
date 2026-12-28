/**
 * The guided tours of QuestMaster's pages (played by `PageTour.vue`). Each step
 * points at an element marked `data-tour="<target>"`; the header's menus carry
 * the same mark on their desktop and phone copies, and fall back to the burger
 * menu on a phone. A step marked `optional` is left out when its element is not
 * on the page (a button only the GM, or only a registered player, has).
 *
 * They replace the old intro.js tours of the `/demo/` pages: every point those
 * explained is here, on the real pages.
 */
// Relative, not "@shared": the e2e suite imports these tours to walk them.
import type { TourStep } from "../shared/tour";

/** The dashboard (`first_visit`, and the "Aide" menu's "Découvrir QuestMaster"). */
export const DASHBOARD_TOUR: TourStep[] = [
  {
    title: "Bienvenue sur QuestMaster",
    text: "L'application des annonces du Club JDR : trouver une partie, s'y inscrire et, pour les MJs, proposer les leurs. La visite avance seule ; « Pause » l'arrête.",
  },
  {
    target: "nav-brand",
    title: "Votre tableau de bord",
    text: "Le logo vous ramène toujours ici, sur votre tableau de bord.",
  },
  {
    target: "dashboard-personal",
    optional: true,
    title: "Votre agenda et vos statistiques",
    text: "Vos prochaines sessions, comme MJ ou comme joueur·euse, puis vos chiffres : temps de jeu, badges, systèmes favoris, partenaires de jeu.",
    note: "Le choix de période (mois, année, depuis le début) change les statistiques.",
  },
  {
    target: "dashboard-open-games",
    title: "Les annonces ouvertes",
    text: "Les parties qui cherchent des joueur·euses. La bordure donne le type : verte pour un one-shot, bleue pour une campagne. Un ruban signale une annonce complète, archivée ou en brouillon.",
  },
  {
    target: "dashboard-all-games",
    optional: true,
    title: "Toutes les annonces",
    text: "La liste complète et sa recherche : tapez un nom, ou des filtres comme type:campagne, système:… ou -statut:complète. Les suggestions s'affichent dès qu'on clique dans le champ, et des requêtes rapides font le travail en un clic.",
    note: "Le bouton ? de la recherche liste tous les filtres.",
  },
  {
    target: "nav-annonces",
    fallback: "nav-burger",
    title: "Les annonces",
    text: "Toutes les annonces et leur recherche. Ses requêtes rapides s'ajoutent les unes aux autres : « Je joue », « Je mène », un événement en cours, « Sauf complètes »…",
    note: "Connecté·e, vous pouvez enregistrer une recherche pour la retrouver en un clic.",
  },
  {
    target: "nav-search",
    title: "La recherche rapide",
    text: "Une annonce par son nom, un ou une MJ, un système, un événement, une page : tapez, puis Entrée. Les filtres des annonces y marchent aussi (type:campagne…).",
    note: "Ctrl K (⌘ K sur Mac) l'ouvre depuis n'importe quelle page.",
  },
  {
    target: "nav-post",
    optional: true,
    title: "Poster une annonce",
    text: "Le bouton « + Annonce » ouvre le formulaire d'une nouvelle annonce.",
  },
  {
    target: "nav-infoMenu",
    fallback: "nav-burger",
    title: "Le menu Informations",
    text: "Les badges et leur classement, le calendrier des parties, les statistiques du club, les systèmes et les VTTs utilisés.",
  },
  {
    target: "nav-helpMenu",
    fallback: "nav-burger",
    title: "Le menu Aide",
    text: "Le centre d'aide répond aux questions sur le club et sur QuestMaster : posez la vôtre en quelques mots. Le menu mène aussi au règlement du club et aux commandes du bot Discord.",
    note: "Sur Discord, /aide cherche dans le même centre d'aide.",
  },
  {
    target: "nav-helpMenu",
    fallback: "nav-burger",
    title: "Revoir les visites",
    text: "Le menu Aide relance cette visite et, pour les MJs, celle du formulaire d'annonce. Sur chaque page qui en a une, le bouton « Visite guidée » la rejoue.",
  },
  {
    target: "nav-login",
    optional: true,
    title: "Me connecter",
    text: "La connexion passe par Discord.",
    note: "Il faut le rôle Joueur·euses sur le serveur du club pour s'inscrire aux parties.",
  },
];

/** A game page, for a member who is not its GM (`first_game`). */
export const GAME_TOUR: TourStep[] = [
  {
    target: "game-hero",
    title: "L'annonce",
    text: "Le nom de la partie, son type, son système, son VTT et son ou sa MJ.",
  },
  {
    target: "game-about",
    title: "Le scénario",
    text: "Le pitch, le ton de la partie (classification, ambiance), les thèmes sensibles et les informations complémentaires du ou de la MJ.",
  },
  {
    target: "game-sessions",
    title: "Les sessions",
    text: "Les dates de jeu. Le ou la MJ en ajoute ou les modifie au fil de la partie.",
  },
  {
    target: "game-calendar",
    optional: true,
    title: "Dans votre agenda",
    text: "Ajoutez une session à votre propre agenda.",
  },
  {
    target: "game-roster",
    title: "Les joueur·euses",
    text: "Qui est inscrit·e, et combien de places restent libres.",
  },
  {
    target: "game-signup",
    optional: true,
    title: "S'inscrire",
    text: "L'inscription vous donne accès au salon Discord de la partie.",
    warning:
      "Lisez bien l'annonce et vérifiez que vous êtes disponible à toutes les dates : une inscription vaut engagement, et tout manquement peut être sanctionné.",
  },
  {
    target: "game-actions",
    title: "Les autres actions",
    text: "Suivre l'annonce en spectateur·ice et, une fois inscrit·e, rejoindre le salon Discord de la partie ou signaler aux admins un comportement contraire au règlement.",
    note: "Après un signalement, un·e admin vous recontacte en message privé.",
  },
];

/** A game page, for its GM (`first_manage`). */
export const MANAGE_TOUR: TourStep[] = [
  {
    target: "manage-edit",
    optional: true,
    title: "Éditer",
    text: "« Édition » remplace les textes de la page par des champs ; enregistrez pour les mettre à jour, sur Discord aussi.",
    note: "Changer le nom renomme aussi le salon et le rôle Discord.",
  },
  {
    target: "manage-publish",
    optional: true,
    title: "Publier",
    text: "Poster l'annonce sur Discord quand elle a été ouverte sans annonce, une fois les inscriptions ouvertes.",
  },
  {
    target: "game-sessions",
    title: "Les sessions",
    text: "Chaque session se modifie ou se supprime depuis sa ligne ; le calendrier et les statistiques suivent.",
  },
  {
    target: "manage-add-session",
    optional: true,
    title: "Ajouter une session",
    text: "« + » planifie une session : elle est inscrite au calendrier, comptée dans les statistiques, et un message avec sa date est posté dans le salon de la partie.",
    note: "La durée s'écrit 3h ou 2h30, comme avec les commandes Discord.",
  },
  {
    target: "game-activity",
    optional: true,
    title: "Le journal",
    text: "Toutes les opérations sur votre annonce : inscriptions, modifications, sessions.",
  },
  {
    target: "manage-status",
    optional: true,
    title: "Ouvrir ou fermer les inscriptions",
    text: "Ouvertes, tout le monde peut s'inscrire ; fermées, seul le « + » de la liste des joueur·euses inscrit encore quelqu'un.",
  },
  {
    target: "manage-players",
    optional: true,
    title: "Gérer les joueur·euses",
    text: "« + » inscrit quelqu'un vous-même ; « × » marque un·e joueur·euse à retirer, puis vous confirmez.",
  },
  {
    target: "manage-panel",
    title: "Gérer l'annonce",
    text: "Notifier les inscrit·es, mettre une campagne en pause, cloner l'annonce, proposer un one-shot à la place d'une session de campagne annulée, archiver la partie terminée.",
    warning: "Archiver supprime le salon et le rôle Discord de la partie.",
  },
];

/** The new-game form, for a GM (`first_post`, and the "Aide" menu's link). */
export const POST_TOUR: TourStep[] = [
  {
    target: "nav-user",
    optional: true,
    title: "Gagner du temps",
    text: "« Mes annonces par défaut », sur votre profil, pré-remplit ce formulaire (système, VTT, description type…) pour vos prochaines annonces.",
  },
  {
    target: "post-basics",
    title: "Nom, type, système et VTT",
    text: "Le nom de l'annonce, One Shot ou Campagne, puis le système de jeu et le VTT.",
    note: "Un système ou un VTT manque ? Demandez à un·e admin de l'ajouter.",
  },
  {
    target: "post-schedule",
    title: "Date et durée",
    text: "La date de la première session, le nombre de sessions et leur durée moyenne, et la fréquence (facultative).",
  },
  {
    target: "post-players",
    title: "Les joueur·euses",
    text: "Le nombre de places, la sélection parmi les inscrit·es, les spectateur·ices, le profil recherché et la création des personnages.",
    note: "Avec la sélection, l'annonce ne se ferme pas d'elle-même une fois complète, sauf si vous fixez un maximum de candidatures.",
  },
  {
    target: "post-description",
    title: "Description",
    text: "Le pitch du scénario, puis les informations complémentaires : un formulaire de sélection, des places réservées, l'usage de l'IA, une partie en anglais…",
  },
  {
    target: "post-restriction",
    title: "Avertissement",
    text: "Tout public, 16+ ou 18+, et les thèmes sensibles, séparés par des virgules.",
  },
  {
    target: "post-classification",
    title: "Classification",
    text: "Action, investigation, interaction ou horreur : les curseurs donnent le ton de votre partie.",
  },
  {
    target: "post-ambience",
    title: "Ambiance",
    text: "L'ambiance attendue autour de la table.",
  },
  {
    target: "post-image",
    title: "Illustration",
    text: "L'URL d'une image pour votre annonce, en lien direct vers l'image.",
  },
  {
    target: "post-actions",
    title: "Enregistrer ou publier",
    text: "Brouillon : rien n'est créé et personne ne peut s'inscrire. Ouvrir sans publier : le salon et le rôle sont créés, les inscriptions ouvertes, sans annonce sur Discord. Publier sur Discord : tout cela, et l'annonce est postée.",
  },
];

/** The admin dashboard (`/admin/`): no first-visit banner, its button and `?visite=1` only. */
export const ADMIN_TOUR: TourStep[] = [
  {
    title: "Bienvenue dans l'administration",
    text: "Les outils des admins du club, et de celles et ceux à qui une permission a été confiée : chacun·e n'y voit que les rubriques que ses permissions ouvrent.",
  },
  {
    target: "admin-waiting",
    title: "Ce qui m'attend",
    text: "Ce qui attend une action de votre part : vos tâches et celles que personne n'a prises, les décisions où vous n'avez pas voté, les projets à valider, les lettres à modérer, les envois Discord en échec. Chaque chiffre mène à sa liste.",
    note: "Les infractions des 7 derniers jours s'y affichent pour information.",
  },
  {
    target: "admin-sidebar",
    title: "Les rubriques",
    text: "Toutes les rubriques, groupées par usage, les plus fréquentes en haut. Une pastille compte ce qui vous y attend ; la rubrique ouverte est mise en avant.",
    note: "Sur un téléphone, les groupes se replient : un groupe replié affiche le total de ses pastilles.",
  },
  {
    target: "admin-daily",
    optional: true,
    title: "Les tâches courantes",
    text: "Ce qui sert toutes les semaines : la todo des admins, les décisions votées, les projets suivis dans le forum des projets et la modération.",
  },
  {
    target: "nav-adminMenu",
    fallback: "nav-burger",
    title: "Le menu Admin",
    text: "Dans l'en-tête, depuis n'importe quelle page : les tâches courantes et les parties, avec leurs pastilles, et leur total sur le bouton. « Toute l'administration » ramène ici.",
  },
  {
    target: "nav-search",
    title: "La recherche rapide",
    text: "Elle trouve aussi les rubriques de l'administration : tapez leur nom, puis Entrée.",
    note: "Ctrl K (⌘ K sur Mac) l'ouvre depuis n'importe quelle page.",
  },
  {
    target: "nav-helpMenu",
    fallback: "nav-burger",
    title: "Le guide des admins",
    text: "Le centre d'aide a son guide des admins, une fiche par rubrique. Une fiche dont la page a une visite guidée la propose ; sur la page, le bouton « Visite guidée » la rejoue.",
  },
];

/** The moderation log (`/admin/infractions/`): its button, `?visite=1` and the help centre. */
export const MODERATION_TOUR: TourStep[] = [
  {
    title: "La modération",
    text: "Le journal de toutes les infractions enregistrées, les plus récentes en premier. Rien n'y est publié et le membre n'est pas prévenu : c'est la mémoire des admins.",
  },
  {
    target: "moderation-member",
    title: "Modérer un membre",
    text: "Son ID Discord, son nom ou son pseudo, puis « Ouvrir » : sa fiche donne son historique et enregistre une nouvelle infraction.",
    note: "La fiche a sa propre visite guidée, qui détaille l'enregistrement.",
  },
  {
    target: "moderation-search",
    title: "Chercher dans le journal",
    text: "Par la règle, la raison ou le membre, ou par gravité avec les requêtes rapides : Note (une information, pas une infraction), Rappel à l'ordre et Avertissement.",
    note: "Une infraction récente assez grave empêche d'adhérer : un avertissement dans les 6 derniers mois, sauf autre réglage dans les paramètres.",
  },
  {
    target: "moderation-log",
    title: "Le journal",
    text: "La date, le membre (son nom ouvre sa fiche), la gravité, l'article du règlement, la raison et l'admin. Au bout de la ligne : le post de modération sur Discord, la correction et la suppression.",
    note: "L'article garde son texte du jour de l'infraction, même si le règlement change ensuite.",
  },
  {
    title: "Sur Discord",
    text: "/avertir enregistre une infraction et /infractions montre l'historique d'un membre, visible par vous seul·e. Un signalement d'un membre arrive dans « À faire », avec un bouton vers la fiche de la personne signalée.",
  },
];

/** A member's moderation history (`/admin/infractions/user/<id>`): its button only. */
export const MEMBER_MODERATION_TOUR: TourStep[] = [
  {
    target: "infraction-article",
    optional: true,
    title: "L'article du règlement",
    text: "Choisi parmi le règlement en vigueur. L'infraction garde son texte de ce jour-là.",
  },
  {
    target: "infraction-breach",
    optional: true,
    title: "Le manquement",
    text: "Le manquement du tableau des sanctions de l'article. QuestMaster compte les infractions du membre pour ce manquement et ses avertissements, et affiche la sanction prévue.",
    note: "C'est une proposition : la gravité reste votre choix.",
  },
  {
    target: "infraction-severity",
    optional: true,
    title: "La gravité",
    text: "Note (une information utile, pas une infraction), Rappel à l'ordre (par défaut) ou Avertissement.",
    warning: "Une infraction assez grave empêche le membre d'adhérer pendant un temps : par défaut un avertissement, la gravité et la durée se règlent dans les paramètres.",
  },
  {
    target: "infraction-reason",
    optional: true,
    title: "La raison",
    text: "Ce qui s'est passé, pour les admins qui liront l'historique plus tard.",
  },
  {
    target: "infraction-link",
    optional: true,
    title: "Le post de modération",
    text: "Le lien vers le post où les admins en ont parlé sur Discord.",
    note: "La date se change pour reporter un fait ancien.",
  },
  {
    target: "infraction-save",
    optional: true,
    title: "Enregistrer",
    text: "L'infraction rejoint l'historique du membre et le journal. Rien n'est publié et le membre n'est pas prévenu.",
    warning: "Prévenez-le vous-même, et agissez vous-même sur Discord (mise en sourdine, exclusion) : QuestMaster ne le fait pas.",
  },
  {
    target: "infraction-history",
    title: "Son historique",
    text: "Toutes ses infractions, les plus récentes en premier, chacune corrigée ou supprimée depuis sa ligne.",
  },
];

/** Every game (`/admin/games/`), for the yearly cleanup: its button, `?visite=1` and the help centre. */
export const ADMIN_GAMES_TOUR: TourStep[] = [
  {
    title: "Toutes les annonces",
    text: "Celles de tous les MJ, brouillons et archivées comprises. On y fait le ménage et on corrige ce qu'un·e MJ ne peut pas faire seul·e.",
  },
  {
    target: "admin-games-search",
    title: "Trouver des annonces",
    text: "Par le nom ou le slug, ou avec les filtres : statut:, type:, mj:, système:, badges:non. Les requêtes rapides font les recherches courantes.",
    note: "Pour le ménage de début d'année : « Sans session depuis 2 mois » et « En pause depuis 3 mois » trouvent les campagnes peut-être oubliées.",
  },
  {
    target: "admin-games-broadcast",
    optional: true,
    title: "Écrire dans les salons",
    text: "Un même message dans le salon de chaque partie ouverte ou complète de la recherche (200 au plus), posté par le bot avec le nom de la partie. Décochez celles à épargner ; le·a MJ est mentionné·e, les joueur·euses si vous le cochez.",
    warning: "Le message part tel quel dans chaque salon : faites d'abord la bonne recherche, puis relisez.",
  },
  {
    target: "admin-games-list",
    title: "La liste",
    text: "Le·a MJ (son nom mène à toutes ses annonces), la dernière session et depuis quand une campagne est en pause. Le crayon ouvre l'éditeur complet : tous les champs et la liste des joueur·euses.",
    note: "Seul un brouillon se supprime ; une annonce publiée s'archive.",
  },
  {
    target: "admin-games-badges",
    optional: true,
    title: "Les badges d'une partie archivée",
    text: "Le trophée distribue les badges de la partie à ses joueur·euses et à son MJ ; coloré, ils sont distribués, et un nouveau clic les retire.",
  },
];

/** The channel categories (`/admin/channels/`): its button, `?visite=1` and the help centre. */
export const CHANNELS_TOUR: TourStep[] = [
  {
    title: "Les catégories de salons",
    text: "Sur Discord, le salon de chaque partie est rangé dans une catégorie de son type, one-shot ou campagne. Discord limite le nombre de salons par catégorie : QuestMaster suit leur remplissage et en ouvre une nouvelle quand il le faut.",
  },
  {
    target: "channels-list",
    title: "Les catégories suivies",
    text: "Leur ID Discord, leur type et leur nombre de salons ; « Presque pleine » marque celles qui ont atteint le seuil. Le crayon corrige un type ou un nombre ; retirer une catégorie arrête seulement de la suivre : elle reste sur Discord.",
  },
  {
    target: "channels-recount",
    title: "Recompter les salons",
    text: "Relit sur Discord le nombre de salons de chaque catégorie, si un salon a été créé ou supprimé à la main.",
  },
  {
    target: "channels-new",
    title: "Créer une catégorie",
    text: "Choisissez le type : le bot crée la catégorie sur Discord, nommée par le modèle de ce type avec le numéro suivant.",
    note: "D'ordinaire, rien à faire : QuestMaster en crée une lui-même quand il le faut.",
  },
  {
    target: "channels-settings",
    title: "La création automatique",
    text: "Chaque jour, QuestMaster recompte les salons ; quand toutes les catégories d'un type ont atteint le seuil, il en crée une nouvelle, nommée par le modèle de son type ({n} y devient son numéro).",
  },
];

/** The messages sent from QuestMaster (`/admin/discord/`): its button, `?visite=1` and the help centre. */
export const DISCORD_MESSAGES_TOUR: TourStep[] = [
  {
    title: "Les messages Discord",
    text: "Le bot poste pour vous un message soigné (texte, embeds, boutons de lien) dans un salon choisi, puis vous le corrigez ou le supprimez d'ici, même des mois plus tard.",
  },
  {
    target: "discord-channels",
    title: "Les salons de publication",
    text: "Les salons où l'on peut poster depuis QuestMaster. « Ajouter un salon » en ajoute un, choisi par son nom parmi ceux du serveur.",
    note: "Le bot doit pouvoir voir le salon et y écrire.",
  },
  {
    target: "discord-compose",
    title: "Composer un message",
    text: "Le salon, le texte, des embeds (titre, description, couleur, image) et jusqu'à cinq boutons de lien, avec l'aperçu tel que Discord l'affichera.",
  },
  {
    target: "discord-sent",
    title: "Les messages envoyés",
    text: "Rangés par salon, cherchés par leur texte. Le crayon corrige un message sur Discord ; la corbeille le supprime, sur Discord aussi.",
  },
];

/** The memberships (`/admin/memberships/`): its button, `?visite=1` and the help centre. */
export const MEMBERSHIPS_TOUR: TourStep[] = [
  {
    title: "Les adhésions",
    text: "Une fois par an, on ouvre la saison ; ensuite, on suit les adhérent·es. Les membres adhèrent depuis la page « Adhérer » de QuestMaster et paient sur HelloAsso.",
  },
  {
    target: "membership-tiers",
    title: "Les formules par saison",
    text: "Chaque saison, son prix, le rôle Discord « Adhérent·es <saison> » que le bot crée, et si elle est ouverte. L'œil montre la page « Adhérer » comme un membre la voit, sans lancer de paiement.",
    note: "Le crayon modifie ce que donne l'adhésion, le lien du règlement intérieur et le texte « Adhérez » du site ; le cadenas ferme ou rouvre la saison.",
  },
  {
    target: "membership-open",
    optional: true,
    title: "Ouvrir une saison",
    text: "L'année et le prix, puis « Ouvrir la saison ». Le bouton de copie d'une saison passée pré-remplit son nom, ses textes et son lien pour la suivante.",
    warning: "La première formule d'une saison est annoncée dans le salon des adhérent·es dès son ouverture : relisez ses textes avant, sur la saison copiée.",
  },
  {
    target: "membership-filters",
    title: "Les adhérent·es d'une saison",
    text: "Choisissez la saison et, si besoin, un statut.",
  },
  {
    target: "membership-add",
    optional: true,
    title: "Une adhésion payée hors HelloAsso",
    text: "En espèces, par chèque ou par virement : l'adhésion est active tout de suite, et le bot donne le rôle si vous indiquez son compte Discord.",
  },
  {
    target: "membership-export",
    title: "Exporter en CSV",
    text: "La saison affichée, avec son filtre de statut, lisible par Excel.",
    note: "Chaque export est journalisé : la liste contient les noms et les e-mails des adhérent·es.",
  },
  {
    target: "membership-members",
    title: "La liste",
    text: "Le nom, l'e-mail, le compte Discord, le statut, la date et le moyen de paiement. Le crayon corrige le nom, l'e-mail ou le statut : passer en Active donne le rôle.",
  },
  {
    title: "Au fil de l'année",
    text: "Peut adhérer un membre qui a déjà joué sur le serveur et sans infraction récente assez grave (voir les paramètres). L'adhésion vaut jusqu'au 31 décembre ; le rôle est gardé en janvier, retiré à partir du 1er février. Un remboursement fait sur HelloAsso retire le rôle.",
  },
];

/** The admins' projects (`/admin/projets/`): its button, `?visite=1` and the help centre. */
export const PROJECTS_TOUR: TourStep[] = [
  {
    title: "Les projets des admins",
    text: "Chaque projet est suivi dans un post du forum des projets, dont le bot tient les étiquettes (type et statut). On en discute dans le post ; la page suit qui le porte, ses tâches, les avis demandés aux admins et ses échéances.",
    note: "Sur Discord, /projet crée un projet, ou fait suivre le post où on le lance.",
  },
  {
    target: "projects-new",
    title: "Nouveau projet",
    text: "Le titre, le type, le statut, qui le porte, l'échéance et après combien de jours sans message il est en sommeil. Le bot ouvre le post avec le premier message et un lien vers la page.",
    note: "Un post déjà ouvert se fait suivre : collez son lien dans « Post existant du forum ».",
  },
  {
    target: "projects-kinds",
    title: "Les types",
    text: "Chaque type est une étiquette du forum des projets, renommée avec lui. Un type qu'un projet porte ne se supprime pas.",
  },
  {
    target: "projects-search",
    title: "Trouver un projet",
    text: "Par son titre ou une personne, ou avec les requêtes rapides : les projets ouverts, les miens (que je porte ou suis), ceux dont la demande d'avis attend ma réponse, ceux en attente, les terminés et abandonnés, et un par type.",
  },
  {
    target: "project-card",
    optional: true,
    title: "Un projet",
    text: "Son type, son statut et qui le porte. En attente, il dit ce qu'il attend. Chaque section ajoute avec son « + » : une tâche, une demande d'avis. Personne n'a écrit dans le post depuis sa période de sommeil ? La carte le signale, et le bot le rappelle une fois dans le post.",
    note: "Les intéressé·es, la période de sommeil et le journal sont repliés en bas de la carte.",
  },
  {
    target: "project-tasks",
    optional: true,
    title: "Les tâches",
    text: "Les étapes du projet sont des tâches de la todo : créées ici, avec une date limite si besoin, elles sont postées dans #admin-todo avec un lien vers le projet. La carte montre qui les a prises (son avatar, un cercle pointillé tant que personne) et signale en rouge celles en retard.",
    note: "Le bot les rappelle dans #admin-todo, comme toute tâche ; rien tant que le projet est en attente.",
  },
  {
    target: "project-validation",
    optional: true,
    title: "L'avis des admins",
    text: "Une consultation ou une validation. Les admins répondent D'accord, Suggestion, Objection ou Sans avis, ici ou avec les boutons du post ; une objection dit sa raison, que le bot écrit dans le post pour en discuter. Une validation se compte comme un vote des admins ; validée, elle devient le cadre validé, en haut de la carte.",
    note: "La veille de sa date, le bot relance celles et ceux qui n'ont pas répondu. Une validation se clôt d'elle-même après sa date ; une consultation, quand la personne qui porte le projet écrit sa conclusion.",
  },
  {
    target: "project-timeline",
    optional: true,
    title: "La frise des échéances",
    text: "Les tâches datées à leur date, celles sans date au jour où elles ont été faites, aujourd'hui, et l'échéance du projet au bout.",
    note: "Le bot rappelle l'échéance dans le post deux jours avant, puis une fois le lendemain si elle passe. Terminer le projet peut terminer aussi ses tâches encore ouvertes.",
  },
  {
    target: "project-progress",
    optional: true,
    title: "Informer",
    text: "« Informer » poste une info dans le post du projet, à votre nom, et la garde dans son journal : on suit le projet sans relire toute la discussion.",
    note: "Le journal, replié à côté, garde toutes les opérations sur le projet et les infos partagées.",
  },
  {
    target: "project-actions",
    optional: true,
    title: "Suivre, mettre en attente, terminer",
    text: "L'étoile « Suivre » pour le suivre, le crayon pour le modifier, la bulle pour son post sur Discord. Le menu « ⋯ » le met en attente (en disant ce qu'il attend, une réponse, un budget…) ou le reprend, le termine avec son bilan ou l'abandonne avec sa raison : le bot l'écrit dans le post, et archive le post à la fin.",
    note: "En attente, un projet n'a aucun rappel ; état:en-attente les liste.",
  },
  {
    target: "projects-stats",
    title: "Les statistiques",
    text: "Par année et par type : les projets ouverts, terminés et abandonnés, la durée médiane des terminés et les tâches datées faites à temps. Aucun classement des admins.",
  },
];

/** The admins' todo (`/admin/todo/`): its button, `?visite=1` and the help centre. */
export const TODO_TOUR: TourStep[] = [
  {
    title: "La todo des admins",
    text: "Les tâches des admins, ici et dans le salon des admins sur Discord, où chaque tâche a son message et ses boutons pour la prendre, la terminer ou la commenter. Ce qui est fait d'un côté se voit de l'autre.",
  },
  {
    target: "todo-new",
    title: "Nouvelle tâche",
    text: "Un titre, une date limite et des sous-tâches si besoin. Sur Discord, /todo en crée une, et « Ajouter à la todo » (clic droit sur un message › Applications) en fait une du message d'un membre, cité dans la tâche.",
    note: "QuestMaster en crée aussi : signalements, envois Discord en échec, départ du serveur d'un·e MJ ou d'un·e joueur·euse d'une partie ouverte, demande du rôle MJ.",
  },
  {
    target: "todo-search",
    title: "Trouver une tâche",
    text: "Par son titre, un commentaire ou une personne, ou avec les requêtes rapides : à traiter, à prendre, mes tâches, les signalements, le journal des tâches faites, et celles de chaque admin.",
    note: "Les tâches terminées sont gardées 12 mois.",
  },
  {
    target: "todo-refresh",
    title: "La mise à jour",
    text: "La liste se met à jour seule toutes les 30 secondes, et attend pendant que vous écrivez : ce qui est fait sur Discord y arrive. Le bouton à droite l'arrête ou la relance.",
  },
  {
    target: "todo-card",
    optional: true,
    title: "Une tâche",
    text: "D'où elle vient et qui l'a créée, sa date limite (en retard, elle passe en rouge), le message cité, ses liens (le projet, le post de modération…) et ses sous-tâches, à cocher.",
  },
  {
    target: "todo-actions",
    optional: true,
    title: "Agir",
    text: "« Prendre », puis « Terminer ». Le crayon la modifie ; « ⋯ » la rend (« Rendre ») ou la prend à qui l'avait (« Reprendre »). « Détails et journal » montre son journal et permet d'ajouter une sous-tâche.",
    note: "Le bot met 👀 sur le message du membre quand quelqu'un prend sa demande ; en la terminant, vous pouvez lui répondre.",
  },
  {
    target: "todo-reply",
    title: "Ma réponse",
    text: "Le message ou le GIF que vous proposez d'habitude au membre quand vous terminez sa demande. Vous le changez au moment de répondre.",
  },
  {
    target: "todo-templates",
    title: "Les modèles",
    text: "Des mots-clés reconnus dans une demande : ils ajoutent leurs sous-tâches, et parfois un bouton (créer le système demandé, ouvrir la fiche de modération).",
  },
  {
    title: "Les rappels",
    text: "Vers 10 h : deux jours avant la date limite, puis le lendemain si elle est passée ; sans date, après 7 jours sans changement. Le message remonte en bas du salon et mentionne la personne qui a la tâche, sinon le rôle admin.",
    warning: "Ne supprimez pas le message d'une tâche sur Discord : terminez la tâche.",
  },
];

/** The gratitude campaigns (`/admin/gratitude/`): its button, `?visite=1` and the help centre. */
export const GRATITUDE_TOUR: TourStep[] = [
  {
    title: "Les lettres de gratitude",
    text: "Une campagne, à Noël ou à la Saint-Valentin : pendant la période d'écriture, les membres s'écrivent des lettres ; elles sont distribuées à l'heure prévue et rangées sur les profils, sous le nom de la campagne.",
    note: "Pendant l'écriture, un bandeau sous l'en-tête y mène les membres.",
  },
  {
    target: "gratitude-new",
    title: "Nouvelle campagne",
    text: "Le formulaire part d'un modèle, Noël ou Saint-Valentin, et a sa propre visite guidée.",
  },
  {
    target: "gratitude-campaigns",
    title: "Les campagnes",
    text: "Chacune avec son moment (à venir, écriture, validation, distribuée), sa période d'écriture, sa distribution et ses lettres à valider. Au bout de la ligne : ses lettres, la page que voient les membres, la modification et la suppression.",
  },
  {
    title: "Les signalements",
    text: "Un membre qui signale une lettre reçue crée une tâche dans « À faire ». Sur la page des lettres, une lettre signalée porte un badge.",
  },
];

/** A gratitude campaign's form (`/admin/gratitude/new`, `<id>/edit`): its button. */
export const GRATITUDE_FORM_TOUR: TourStep[] = [
  {
    target: "gratitude-models",
    optional: true,
    title: "Partir d'un modèle",
    text: "Noël ou Saint-Valentin remplit le formulaire : nom, couleur, introduction, dates et règles. Tout reste modifiable.",
  },
  {
    target: "gratitude-name",
    title: "Le nom",
    text: "Le titre du groupe où les lettres apparaissent sur les profils. L'emoji, la couleur du bandeau et l'introduction le complètent.",
  },
  {
    target: "gratitude-calendar",
    title: "Le calendrier",
    text: "L'ouverture et la fin de l'écriture, puis la distribution, à l'heure de Paris. Les lettres sont distribuées seules à cette heure, et c'est annoncé dans le salon des membres.",
    note: "Entre la fin de l'écriture et la distribution, les admins valident les lettres.",
  },
  {
    target: "gratitude-rules",
    title: "Les règles",
    text: "La validation par les admins (seules les lettres validées sont distribuées), les lettres anonymes (le nom est caché au destinataire, jamais aux admins) et le nombre de lettres par membre : vide pour une par destinataire, 1 pour une Saint-Valentin.",
    warning: "Une fois les lettres distribuées, la validation ne se change plus.",
  },
];

/** A gratitude campaign's letters (`/admin/gratitude/<id>/letters`): its button. */
export const GRATITUDE_LETTERS_TOUR: TourStep[] = [
  {
    target: "gratitude-summary",
    title: "Où en est la campagne",
    text: "Son moment, les lettres à valider, validées et refusées, et la date de distribution. Une lettre validée après la distribution arrive aussitôt ; refusée, elle est retirée à son destinataire.",
  },
  {
    target: "gratitude-bulk",
    optional: true,
    title: "Tout valider, distribuer",
    text: "Valider d'un coup les lettres en attente. Une fois l'écriture finie, « Distribuer maintenant » les envoie avant l'heure prévue et prévient le salon des membres.",
  },
  {
    target: "gratitude-status",
    optional: true,
    title: "Par statut",
    text: "Les lettres à valider d'abord, puis les validées, les refusées ou toutes.",
  },
  {
    target: "gratitude-letter",
    optional: true,
    title: "Une lettre",
    text: "Qui l'a écrite, même anonyme, à qui, et son texte. Un badge signale une lettre anonyme ou signalée. Valider ou Refuser, une à une.",
  },
];

/** The settings (`/admin/settings/`): a map of its sections; its button, `?visite=1` and the help centre. */
export const SETTINGS_TOUR: TourStep[] = [
  {
    title: "Les paramètres",
    text: "Trois blocs : les réglages du club, le cache, puis les identifiants qui remplacent la configuration du serveur. Rien ne s'enregistre avant le bouton « Enregistrer » de son bloc.",
  },
  {
    target: "settings-display",
    title: "Affichage",
    text: "Combien de cartes par page, et combien de sessions et d'annonces sur le tableau de bord.",
  },
  {
    target: "settings-channels",
    title: "Les salons de partie",
    text: "Un serveur Discord est limité en rôles. Activé, les nouvelles parties n'ont plus de rôle dédié : les joueur·euses reçoivent un accès individuel au salon.",
    note: "Les parties existantes ne changent pas.",
  },
  {
    target: "settings-profiles",
    title: "Les profils Discord",
    text: "Combien de profils le planificateur rafraîchit à chaque passage : c'est ainsi qu'il repère les départs du serveur. Trop, et Discord limite les requêtes.",
  },
  {
    target: "settings-membership",
    title: "Les adhésions",
    text: "La gravité d'infraction qui bloque l'adhésion, et pendant combien de mois.",
  },
  {
    target: "settings-gm-role",
    title: "Le rôle MJ",
    text: "Ce que fait /role-mj sur Discord : le rôle donné par les admins seulement, sur demande, ou en libre-service.",
  },
  {
    target: "settings-votes",
    title: "Les votes des admins",
    text: "La majorité qui adopte une décision ou la validation d'un projet, le minimum de votes Pour ou Contre, et si un vote se clôt dès que tous les admins ont voté.",
  },
  {
    target: "settings-projects",
    title: "Les projets des admins",
    text: "L'heure à laquelle le bot envoie, une fois par jour, les rappels des projets dans leurs posts.",
  },
  {
    target: "settings-save",
    title: "Enregistrer les réglages",
    text: "Un seul bouton pour toutes les sections au-dessus.",
  },
  {
    target: "settings-cache",
    title: "Le cache",
    text: "Vide une donnée gardée en mémoire (systèmes, badges, statistiques…) après une correction faite à la main en base. « Site vitrine » et « Tout vider » font aussi recharger ses pages au site.",
  },
  {
    target: "settings-overrides",
    title: "Les identifiants Discord",
    text: "Serveur, rôles, salons, l'invitation du site, le lien du règlement des MJ : la valeur en vigueur s'affiche sous chaque champ ; videz-le pour revenir à celle du serveur.",
    warning: "Une erreur ici peut casser QuestMaster : vérifiez l'identifiant avant d'enregistrer.",
  },
];

/** The public site's home page texts (`/admin/site/home/`): its button and `?visite=1`. */
export const SITE_HOME_TOUR: TourStep[] = [
  {
    title: "L'accueil du site",
    text: "Les titres et les textes de la page d'accueil du site du club. Les chiffres, les parties, les sessions et les actualités s'y remplissent seuls ; le texte « Adhérez au Club JDR » se change dans Adhésions.",
  },
  {
    target: "site-home-section",
    title: "Ses blocs",
    text: "Un cadre par bloc de la page, dans l'ordre du site. Les textes longs sont en Markdown ; un champ vidé reprend son texte par défaut.",
  },
  {
    target: "site-home-actions",
    optional: true,
    title: "Aperçu et enregistrement",
    text: "« Voir l'aperçu » ouvre le site avec ce qui est tapé, sans rien enregistrer (le lien vaut une heure). « Enregistrer » le met en ligne aussitôt.",
    note: "Modifier l'accueil demande le droit « Publier le contenu du site ».",
  },
];

/** The public site's pages (`/admin/site/pages/`): its button and `?visite=1`. */
export const SITE_PAGES_TOUR: TourStep[] = [
  {
    title: "Les pages du site",
    text: "Les pages fixes du site, à l'adresse /<slug>/, avec un niveau de sous-pages et une place dans le menu du site. Rédiger demande le droit « Rédiger le contenu du site », publier celui de « Publier ».",
  },
  {
    target: "site-pages-new",
    title: "Nouvelle page",
    text: "Le formulaire a sa propre visite guidée : le texte, la publication, la place dans le menu et le référencement.",
  },
  {
    target: "site-pages-search",
    title: "Trouver une page",
    text: "Par son titre ou son slug, ou avec des filtres : statut:brouillon, menu:oui, seo:<50 pour celles dont le score de référencement est faible.",
  },
  {
    target: "site-pages-list",
    title: "La liste",
    text: "Chaque page avec son adresse (une sous-page sous sa page parente), son statut, sa place dans le menu, son score de référencement et sa dernière modification. Le titre ouvre le formulaire.",
  },
  {
    target: "site-pages-redirects",
    title: "Les redirections",
    text: "Changer l'adresse d'une page publiée crée une redirection depuis l'ancienne. Les autres se gèrent ici.",
  },
];

/** The public site's news (`/admin/site/posts/`): its button, `?visite=1` and the help centre. */
export const SITE_POSTS_TOUR: TourStep[] = [
  {
    title: "Les actualités du site",
    text: "Les articles du blog du club, à l'adresse /actualites/<slug>/. Rédiger demande le droit « Rédiger le contenu du site », publier celui de « Publier ».",
  },
  {
    target: "site-posts-new",
    title: "Nouvelle actualité",
    text: "Le formulaire a sa propre visite guidée. Un article peut partir d'un modèle.",
  },
  {
    target: "site-posts-templates",
    title: "Les modèles",
    text: "Un article tout prêt, rempli pour un mois avec {mois}, {parties_du_mois}… Le modèle mensuel donne chaque 1er du mois un brouillon sur le mois passé, et une tâche pour le relire.",
    note: "Un brouillon fait d'un modèle n'est jamais publié seul.",
  },
  {
    target: "site-posts-search",
    title: "Trouver un article",
    text: "Par son titre ou son slug, ou avec des filtres : auteur:…, seo:<50 pour ceux dont le score de référencement est faible.",
  },
  {
    target: "site-posts-list",
    title: "La liste",
    text: "Chaque article avec son statut, sa date de publication (une date future le programme), son auteur·rice et son score de référencement. Le titre ouvre le formulaire.",
  },
  {
    target: "site-posts-redirects",
    title: "Les redirections",
    text: "Changer l'adresse d'un article publié crée une redirection depuis l'ancienne. Les autres se gèrent ici.",
  },
];

/** A page or a news article of the site (`/admin/site/pages/new`, `…/posts/new`, their edit pages): its button. */
export const SITE_CONTENT_TOUR: TourStep[] = [
  {
    target: "site-content-template",
    optional: true,
    title: "Partir d'un modèle",
    text: "Un modèle d'article remplit le formulaire pour le mois choisi. Tout reste modifiable.",
  },
  {
    target: "site-content-text",
    title: "Le texte",
    text: "Le titre, le slug (la fin de l'adresse, tiré du titre si vide), le chapeau d'un article (son résumé dans les listes) et le contenu en Markdown : le titre est déjà le titre principal, les sous-titres commencent à ##.",
    note: "Renommer le slug d'un contenu publié crée une redirection depuis l'ancienne adresse.",
  },
  {
    target: "site-content-publication",
    title: "La publication",
    text: "Le statut, réservé au droit « Publier ». Pour un article : sa date (une date future programme la publication), sa couverture et l'annonce sur Discord, postée une fois quand il est en ligne. Pour une page : sa page parente et sa place dans le menu du site.",
  },
  {
    target: "site-content-save",
    title: "Enregistrer",
    text: "L'enregistrement reste sur le formulaire. Un contenu en ligne ne se modifie plus qu'avec le droit « Publier ».",
  },
  {
    target: "site-content-links",
    title: "Voir le résultat",
    text: "« Voir l'aperçu sur le site » ouvre le brouillon tel qu'il sera (le lien vaut une heure), « Voir en ligne » la version publiée. Un article s'enregistre aussi comme modèle.",
  },
  {
    target: "site-content-seo",
    title: "Le référencement",
    text: "L'expression clé principale, le titre et la méta-description pour Google, avec leur longueur, l'image de partage sur les réseaux sociaux et, si besoin, la demande de ne pas indexer.",
  },
  {
    target: "site-content-serp",
    title: "L'aperçu dans Google",
    text: "Le résultat de recherche tel qu'il s'affichera, mis à jour pendant la saisie.",
  },
  {
    target: "site-content-analysis",
    title: "L'analyse en direct",
    text: "Un score sur 100 et ses vérifications, calculés dans votre navigateur, sans service externe, et comparés aux autres contenus du site. C'est indicatif.",
  },
];

/** The rules' draft (`/admin/reglement/`, `/admin/reglement/mj/`): its button, `?visite=1` and the help centre. */
export const RULES_TOUR: TourStep[] = [
  {
    title: "Le règlement",
    text: "Vous modifiez un brouillon que personne ne voit. « Publier » en fait la nouvelle version, sur QuestMaster, sur le site et dans le salon Discord du règlement.",
  },
  {
    target: "rules-documents",
    title: "Deux règlements",
    text: "Celui du Club, que chaque membre accepte avant de s'inscrire à une partie, et celui des MJ, accepté avant d'ouvrir ou de publier une annonce.",
    note: "Un·e MJ ou un·e admin peut toujours inscrire un·e joueur·euse qui n'a pas accepté.",
  },
  {
    target: "rules-publish",
    title: "Publier",
    text: "La version en vigueur et le nombre d'articles changés depuis. « Publier » fige le brouillon en une nouvelle version ; les anciennes restent, et une infraction cite l'article tel qu'il était.",
    warning: "« Demander une nouvelle acceptation » est pour un vrai changement de règle : chacun·e devra accepter de nouveau. Pas pour une coquille.",
  },
  {
    target: "rules-articles",
    title: "Les articles",
    text: "Dans l'ordre du règlement : les flèches les déplacent, et leur numéro suit. La colonne « Dans le salon » dit si le salon montre la version courte, avec un bouton « Détail », ou le texte complet.",
    note: "Retirer un article du brouillon le laisse dans les versions déjà publiées.",
  },
  {
    target: "rules-new",
    optional: true,
    title: "Nouvel article",
    text: "Le formulaire a sa propre visite guidée : le texte, la version courte et le tableau des sanctions.",
  },
  {
    target: "rules-public",
    title: "La page publique",
    text: "Le règlement tel que les membres le lisent, dans sa version publiée.",
  },
];

/** An article of the rules' draft (`/admin/reglement/new`, `<id>/edit`, the same under `mj/`): its button. */
export const RULE_ARTICLE_TOUR: TourStep[] = [
  {
    title: "Un article du règlement",
    text: "Il rejoint le brouillon : rien n'est visible avant que le règlement soit publié.",
  },
  {
    target: "rule-title",
    title: "Le titre",
    text: "Un émoji et un titre, sans numéro : le numéro suit l'ordre des articles.",
  },
  {
    target: "rule-summary",
    title: "La version courte",
    text: "Ce que montre le salon Discord du règlement, avec un bouton « Détail » vers le texte complet. Vide, le salon montre le texte complet.",
  },
  {
    target: "rule-body",
    title: "Le texte complet",
    text: "C'est lui qui fait foi. En Markdown ; un salon s'écrit <#identifiant|Nom affiché>, une commande `/signaler`.",
  },
  {
    target: "rule-breaches",
    title: "Le tableau des sanctions",
    text: "Chaque façon d'enfreindre l'article, et sa sanction la première fois, la deuxième… jusqu'à la quatrième, avec une précision si besoin. Il s'affiche sous l'article.",
    note: "La modération s'en sert : elle propose la sanction qui revient au membre selon ses infractions passées.",
  },
];

/** The help centre's articles (`/admin/aide/`): its button, `?visite=1` and the help centre. */
export const HELP_ADMIN_TOUR: TourStep[] = [
  {
    title: "L'aide",
    text: "Le centre d'aide (/aide/) et /aide sur Discord cherchent dans trois sources : la FAQ, écrite ici ; le mode d'emploi de QuestMaster, qui vient du code ; les articles du règlement publié.",
  },
  {
    target: "help-sources",
    title: "Les sources",
    text: "Un onglet par source. Le mode d'emploi et le règlement ne se rédigent pas ici : seuls leurs réglages de recherche changent.",
  },
  {
    target: "help-new",
    title: "Nouvelle question",
    text: "Un article de la FAQ, du guide des MJ ou du guide des admins. Le formulaire a sa propre visite guidée.",
  },
  {
    target: "help-bulk",
    optional: true,
    title: "Plusieurs à la fois",
    text: "Cochez des questions, puis Publier, Dépublier, Mettre en avant (proposées quand rien n'est tapé dans la recherche) ou Retirer de la mise en avant.",
  },
  {
    target: "help-list",
    optional: true,
    title: "La FAQ",
    text: "Dans l'ordre du salon Discord de la FAQ, que le bot tient à jour : les flèches la réordonnent. Chaque question avec sa catégorie, son état et les avis des lecteur·ices.",
  },
  {
    target: "help-search-settings",
    title: "La recherche",
    text: "Les synonymes du club (« MJ, meneur, maître du jeu »), une case pour essayer une question, les recherches restées sans réponse et les réponses jugées peu utiles.",
    note: "Une question souvent posée sans réponse mérite un article, ou une formulation de plus.",
  },
];

/** A help centre article (`/admin/aide/new`, `<id>/edit`): its button. */
export const HELP_ARTICLE_TOUR: TourStep[] = [
  {
    target: "help-article-source",
    optional: true,
    title: "Un article venu d'ailleurs",
    text: "Son texte vient du code ou du règlement publié, et se change là-bas. Ici, seuls ses réglages de recherche changent.",
  },
  {
    target: "help-article-question",
    optional: true,
    title: "La question",
    text: "Telle qu'un membre la poserait.",
  },
  {
    target: "help-article-answer",
    optional: true,
    title: "La réponse",
    text: "La réponse courte, sous la question dans le salon Discord et dans les résultats, puis le détail, derrière le bouton « Réponse » sur Discord. En Markdown.",
  },
  {
    target: "help-article-audience",
    optional: true,
    title: "Pour qui",
    text: "Une catégorie, et « Surtout pour » : tout le monde ou les joueur·euses (la FAQ), les MJ (le guide des MJ) ou les admins (le guide des admins).",
    note: "Le guide des admins n'est lu que par les admins et les personnes qui ont une permission d'administration, jamais dans le salon de la FAQ ni sur le site.",
  },
  {
    target: "help-article-link",
    optional: true,
    title: "La page où le faire",
    text: "Le bouton « Y aller » de l'article. Si cette page a une visite guidée, l'article la propose aussi.",
  },
  {
    target: "help-article-wordings",
    optional: true,
    title: "Les mots des membres",
    text: "« lapin », « no-show », « joueur pas venu » : les mots que les membres emploient comptent autant que la question dans la recherche.",
  },
  {
    target: "help-article-publish",
    optional: true,
    title: "Publier",
    text: "Publiée, la question est lue et trouvée. Cochée « Dans le salon Discord de la FAQ », le bot l'y poste et met son message à jour à chaque modification.",
  },
  {
    target: "help-article-extra",
    title: "Les formulations ajoutées",
    text: "Gardées à part : une mise en production ne les remplace jamais. « Mise en avant » propose l'article quand rien n'est tapé.",
  },
];

/** One's own profile (`/profil/`), on a section without its own tour: its button, `?visite=1` and the help centre. */
export const PROFILE_TOUR: TourStep[] = [
  {
    target: "profile-header",
    title: "Votre profil",
    text: "Tel que les membres le voient : vos rôles, depuis quand vous êtes membre, vos infos et vos chiffres de jeu.",
    note: "Seuls les membres connectés voient les profils. Le nom de chaque membre mène au sien.",
  },
  {
    target: "profile-facts",
    title: "Mes infos",
    text: "Votre tranche d'âge, puis, si vous voulez, votre genre et votre expérience du jeu de rôle. Une info que vous n'affichez pas porte un cadenas : vous seul·e la voyez.",
  },
  {
    target: "profile-sections",
    title: "Les sections",
    text: "Vos parties en cours, vos envies de jeu, les remerciements reçus, vos badges, vos statistiques et votre entourage de jeu, les membres avec qui vous jouez le plus.",
  },
  {
    target: "profile-private",
    optional: true,
    title: "Visibles par vous seul·e",
    text: "Vos recherches enregistrées et, pour les MJ, vos annonces par défaut. Personne d'autre ne les voit.",
  },
  {
    title: "Une visite par section",
    text: "Les envies de jeu, les remerciements, vos recherches et vos annonces par défaut ont leur propre visite : ouvrez la section, puis « Visite guidée ».",
  },
];

/** The profile's play wishes (`/profil/?onglet=envies`). */
export const PROFILE_WISHES_TOUR: TourStep[] = [
  {
    target: "profile-wishes",
    title: "Vos envies de jeu",
    text: "Les systèmes que vous aimez jouer ou mener, avec un mot si vous voulez, les ambiances recherchées, les VTT que vous acceptez et vos disponibilités dans la semaine, visibles par vous seul·e.",
  },
  {
    target: "profile-wishes-edit",
    optional: true,
    title: "Les modifier",
    text: "Une rubrique laissée vide ne filtre rien : toutes les ambiances, tous les VTT.",
  },
  {
    title: "À quoi elles servent",
    text: "Sur la page Annonces, « Mes envies » retient les parties de vos systèmes, ambiances et VTT, et « Dans mes dispos » celles qui tombent sur vos disponibilités.",
    note: "Sur la page d'un système, dites que vous voulez y jouer ou le faire tourner : les MJ voient qui est intéressé·e.",
  },
];

/** The profile's thanks (`/profil/?onglet=remerciements`). */
export const PROFILE_THANKS_TOUR: TourStep[] = [
  {
    target: "profile-kudos",
    title: "Vos pouces",
    text: "Les remerciements de vos partenaires de table. Ils sont privés : les autres membres n'en voient que le nombre. Reçus, vous pouvez en signaler un ; envoyés, les réécrire ou les retirer.",
  },
  {
    target: "profile-letters",
    optional: true,
    title: "Vos lettres de gratitude",
    text: "Les lettres reçues lors des campagnes du club, sous le nom de chaque campagne. Une lettre gênante se signale.",
  },
  {
    title: "Remercier à votre tour",
    text: "Après une session jouée ensemble, le bouton « Laisser un pouce » du profil d'un·e partenaire ou de votre MJ propose vos parties en commun : un pouce par partie, avec un message et un GIF si vous voulez.",
  },
];

/** The profile's saved searches (`/profil/?onglet=recherches`). */
export const PROFILE_SEARCHES_TOUR: TourStep[] = [
  {
    target: "profile-searches",
    title: "Vos recherches",
    text: "Chaque recherche enregistrée, avec ses filtres. Ouvrez-la, renommez-la, déplacez-la ou supprimez-la. Changer ses filtres ouvre la liste des annonces, qui propose ensuite de la mettre à jour.",
  },
  {
    title: "En enregistrer une",
    text: "Sur la page Annonces, choisissez vos filtres, puis enregistrez la recherche sous un nom. Elle s'ouvre ensuite en un clic depuis la recherche rapide de l'en-tête, sans rien taper.",
  },
];

/** A GM's game defaults (`/profil/?onglet=annonces`). */
export const PROFILE_DEFAULTS_TOUR: TourStep[] = [
  {
    target: "profile-defaults",
    title: "Vos annonces par défaut",
    text: "Le système, le VTT, la description type, les informations complémentaires… que vous reprenez souvent. Chaque nouvelle annonce commence remplie avec ces valeurs : vous ne changez que ce qui diffère.",
  },
  {
    title: "Repartir d'une annonce",
    text: "Pour reprendre une annonce précise plutôt que vos valeurs par défaut, clonez-la depuis sa page.",
  },
];

/** The tour of a profile section (`?onglet=`): its own, or the profile's for the sections that only show. */
export function profileTour(section: string): TourStep[] {
  const own: Record<string, TourStep[]> = {
    envies: PROFILE_WISHES_TOUR,
    remerciements: PROFILE_THANKS_TOUR,
    recherches: PROFILE_SEARCHES_TOUR,
    annonces: PROFILE_DEFAULTS_TOUR,
  };
  return own[section] ?? PROFILE_TOUR;
}

/** The game list (`/annonces/`): its button, `?visite=1` and the help centre. */
export const GAMES_TOUR: TourStep[] = [
  {
    title: "Les annonces",
    text: "Toutes les parties du club. Par défaut, celles qui cherchent encore des joueur·euses, les plus proches d'abord ; la liste se met à jour seule quand une annonce change.",
  },
  {
    target: "search-field",
    title: "Chercher",
    text: "Le nom d'une annonce, ou des filtres de la forme clé:valeur : type:campagne, système:…, statut:complète. Un - devant exclut : -statut:complète. Les suggestions s'affichent dès qu'on clique dans le champ.",
    note: "L'adresse de la page garde les filtres : vous pouvez la partager.",
  },
  {
    target: "search-help",
    title: "Tous les filtres",
    text: "Le bouton ? liste toutes les clés et leurs valeurs.",
  },
  {
    target: "search-quick",
    title: "Les requêtes rapides",
    text: "Elles s'ajoutent les unes aux autres : « Je joue », « Je mène », un événement en cours, puis le statut, le type, le public et le moment dans leurs menus. Connecté·e, « Mes envies » et « Dans mes dispos » retiennent les parties qui vous correspondent.",
    note: "Vos envies et vos disponibilités se règlent sur votre profil, onglet « Envies de jeu ».",
  },
  {
    target: "search-saved",
    optional: true,
    title: "Vos recherches enregistrées",
    text: "Enregistrez les filtres choisis sous un nom : la recherche revient ici en un clic, et dans la recherche rapide de l'en-tête. Votre profil les renomme, les réordonne ou les supprime.",
  },
  {
    target: "games-card",
    optional: true,
    title: "Une annonce",
    text: "Le système, le ou la MJ, la date et les places libres. La bordure est verte pour un one-shot, bleue pour une campagne ; un ruban signale une annonce complète, archivée ou en brouillon. La carte ouvre sa page, où l'on s'inscrit.",
  },
];
