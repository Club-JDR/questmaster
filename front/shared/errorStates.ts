/**
 * The words of the error pages (`ErrorState.vue`): one kind per thing that went
 * wrong, each with its badge, its title and what to do. The club's tone, as on
 * the public site: a dice roll that failed, never a stack trace.
 */

export const ERROR_KINDS = ["not-found", "forbidden", "failed", "stale", "offline"] as const;
export type ErrorKind = (typeof ERROR_KINDS)[number];

export interface ErrorWords {
  /** The badge above the title: "Erreur 404". */
  badge: string;
  title: string;
  message: string;
}

export const ERROR_WORDS: Record<ErrorKind, ErrorWords> = {
  "not-found": {
    badge: "Erreur 404",
    title: "Cette page s'est perdue dans le donjon",
    message:
      "Le lien est peut-être ancien, ou la page a été déplacée : même un jet de Perception ne la retrouverait pas.",
  },
  forbidden: {
    badge: "Erreur 403",
    title: "Cette porte est scellée",
    message: "Il faudrait une autre clé : cette page n'est pas ouverte à votre compte.",
  },
  failed: {
    badge: "Erreur",
    title: "Échec critique",
    message:
      "QuestMaster a raté son jet de sauvegarde. Relancez les dés : ça passe souvent au deuxième essai.",
  },
  stale: {
    badge: "Nouvelle version",
    title: "Une nouvelle édition des règles est sortie",
    message:
      "QuestMaster a été mis à jour pendant votre partie : rechargez la page pour jouer avec la dernière version.",
  },
  offline: {
    badge: "Hors ligne",
    title: "Le lien avec la table est rompu",
    message: "Votre appareil semble hors ligne. La page reprendra d'elle-même au retour du réseau.",
  },
};

/** What a resource that is not there says after its name ("Annonce introuvable"). */
export const MISSING_RESOURCE =
  "Le lien est peut-être ancien, ou ce qu'il désignait s'est perdu dans le brouillard de guerre.";

/** What a failed load adds to the page's own words. */
export const TRY_AGAIN = "Relancez les dés : ça passe souvent au deuxième essai.";

/**
 * The kind shown: a load or a piece of code that failed while the device is
 * offline is said to be offline, the one thing the visitor can fix.
 *
 * @param kind - What the page says went wrong.
 * @param online - `navigator.onLine`.
 * @returns The kind to show.
 */
export function shownKind(kind: ErrorKind, online: boolean): ErrorKind {
  return !online && (kind === "failed" || kind === "stale") ? "offline" : kind;
}

/** "Annonce introuvable." as a title: no final full stop. */
export function asTitle(sentence: string): string {
  return sentence.trim().replace(/\.$/, "");
}
