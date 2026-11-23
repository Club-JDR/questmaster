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
    text: "La liste complète, avec une recherche par nom, système, VTT, type, statut ou restriction.",
  },
  {
    target: "nav-annoncesMenu",
    fallback: "nav-burger",
    title: "Le menu Annonces",
    text: "Les annonces ouvertes et « Mes parties », celles où vous jouez.",
    note: "Pour les MJs : « Mes annonces » et « Poster une annonce ».",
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
    title: "Revoir les visites",
    text: "Le menu Aide relance cette visite et, pour les MJs, celle du formulaire d'annonce. Sur chaque page qui en a une, le bouton « Visite guidée » la rejoue.",
    note: "Il liste aussi les commandes du bot Discord.",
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
    target: "manage-panel",
    title: "Vos actions de MJ",
    text: "Toutes les actions sur votre annonce sont réunies ici. Passons-les en revue.",
  },
  {
    target: "manage-edit",
    optional: true,
    title: "Éditer",
    text: "Revenir au formulaire pour modifier le contenu de l'annonce.",
    warning: "Une fois l'annonce ouverte, son type et son nom ne changent plus.",
  },
  {
    target: "manage-players",
    optional: true,
    title: "Gérer les joueur·euses",
    text: "« + » inscrit quelqu'un vous-même ; « × » marque un·e joueur·euse à retirer, puis vous confirmez.",
  },
  {
    target: "manage-notify",
    optional: true,
    title: "Notifier",
    text: "Envoyer un message à tous les inscrit·es, dans le salon de la partie.",
  },
  {
    target: "manage-add-session",
    optional: true,
    title: "Ajouter une session",
    text: "Planifier une nouvelle session de jeu : elle est inscrite au calendrier, comptée dans les statistiques, et un message avec sa date est posté dans le salon de la partie.",
  },
  {
    target: "manage-publish",
    optional: true,
    title: "Publier",
    text: "Poster l'annonce sur Discord quand elle a été ouverte sans annonce.",
  },
  {
    target: "manage-status",
    optional: true,
    title: "Ouvrir ou fermer les inscriptions",
    text: "Ouverte, tout le monde peut s'inscrire ; fermée, seul le « + » de la liste des joueur·euses inscrit encore quelqu'un.",
  },
  {
    target: "manage-clone",
    optional: true,
    title: "Cloner ou one-shot ponctuel",
    text: "Repartir de cette annonce pour en poster une nouvelle, pré-remplie ; ou, pour une campagne, remplacer une session annulée par un one-shot.",
  },
  {
    target: "manage-archive",
    optional: true,
    title: "Archiver",
    text: "Clore une partie terminée.",
    warning: "Archiver supprime le salon et le rôle Discord de la partie, et distribue les badges.",
  },
  {
    target: "game-sessions",
    title: "Les sessions",
    text: "Chaque session se modifie ou se supprime depuis sa ligne ; le calendrier et les statistiques suivent.",
  },
  {
    target: "game-activity",
    optional: true,
    title: "Le journal",
    text: "Toutes les opérations sur votre annonce : inscriptions, modifications, sessions.",
  },
];

/** The new-game form, for a GM (`first_post`, and the "Aide" menu's link). */
export const POST_TOUR: TourStep[] = [
  {
    target: "nav-user",
    optional: true,
    title: "Gagner du temps",
    text: "« Mes préférences », dans votre menu, pré-remplit ce formulaire (système, VTT, description type…) pour vos prochaines annonces.",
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
    note: "Avec la sélection, l'annonce ne se ferme pas d'elle-même une fois complète.",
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
