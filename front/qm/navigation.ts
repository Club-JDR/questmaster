/**
 * QuestMaster's menus, as in `qm/templates/base.j2`: same entries, same
 * "disabled until logged in / GM" rules. Entries on a migrated path are
 * router links; the others are plain links to the Jinja pages.
 */

import type { Schemas } from "@shared/api/client";

export type Requirement = "user" | "gm" | "poster";

export interface NavLink {
  kind: "link";
  label: string;
  href: string;
  id?: string;
  requires?: Requirement;
  icon?: string;
}

export interface NavTitle {
  kind: "title";
  label: string;
}

export interface NavSeparator {
  kind: "separator";
}

export type NavEntry = NavLink | NavTitle | NavSeparator;

export interface NavMenu {
  label: string;
  id: string;
  entries: NavEntry[];
}

type User = Schemas["User"];
type SpecialEvent = Schemas["SpecialEvent"];

const link = (label: string, href: string, extra: Partial<NavLink> = {}): NavLink => ({
  kind: "link",
  label,
  href,
  ...extra,
});
const title = (label: string): NavTitle => ({ kind: "title", label });
const separator: NavSeparator = { kind: "separator" };

/** Whether a user may follow a link (else it is shown disabled). */
export function isAllowed(entry: NavLink, user: User | null): boolean {
  switch (entry.requires) {
    case undefined:
      return true;
    case "user":
      return user !== null;
    case "gm":
      return user?.is_gm === true;
    case "poster":
      return user?.is_gm === true && user.can_post_games;
  }
}

/** Whether the admin menu applies (admins, or a delegated capability). */
export function showsAdmin(user: User | null): boolean {
  return user !== null && (user.is_admin || user.permissions.length > 0);
}

/**
 * The menus for a user.
 *
 * @param user - Logged-in user, or null.
 * @param activeEvents - Active special events (listed under "Annonces").
 * @returns The menus, in display order.
 */
export function buildMenus(user: User | null, activeEvents: SpecialEvent[]): NavMenu[] {
  const events: NavEntry[] = activeEvents.length
    ? [
        title("Événements"),
        ...activeEvents.map((event) =>
          link(`${event.emoji ?? ""} ${event.name}`.trim(), `/annonces/evenement/${event.id}/`),
        ),
        separator,
      ]
    : [];
  return [
    {
      label: "Annonces",
      id: "annoncesMenu",
      entries: [
        ...events,
        ...(user ? [link("Tableau de bord", "/", { id: "dashboardLink" })] : []),
        title("Joueur·euses"),
        link("Annonces ouvertes", "/annonces/", { id: "openGames" }),
        link("Mes parties", "/mes_parties/", { id: "myPlayerGames", requires: "user" }),
        separator,
        title("MJs"),
        link("Mes annonces", "/mes_annonces/", { id: "myGmGames", requires: "gm" }),
        link("Poster une annonce", "/annonce/", { id: "postNewGame", requires: "poster" }),
      ],
    },
    {
      label: "Informations",
      id: "infoMenu",
      entries: [
        link("Badges", "/badges/", { id: "trophiesLink", requires: "user" }),
        link("Classement", "/badges/classement/", { id: "trophiesLeaderboardLink" }),
        link("Calendrier", "/calendrier/", { id: "calendarLink" }),
        link("Statistiques", "/stats/", { id: "statsLink" }),
        link("Systèmes", "/systemes/", { id: "systemsLink" }),
        link("VTTs", "/vtts/", { id: "vttsLink" }),
      ],
    },
    {
      label: "Aide",
      id: "demoMenu",
      entries: [
        link("Générale", "/demo/", { id: "playerDemo" }),
        link("Tableau de bord", "/demo/tableau-de-bord/", { id: "dashboardDemo" }),
        link("M'inscrire", "/demo/inscription/"),
        title("MJs"),
        link("Poster une annonce", "/demo/poster/", { requires: "gm" }),
        link("Gérer une annonce", "/demo/gerer/", { requires: "gm" }),
        separator,
        link("Commandes Discord", "/aide/commandes-discord/", { icon: "ph-discord-logo" }),
      ],
    },
  ];
}
