/**
 * QuestMaster's menus, and their "disabled until logged in / GM" rules
 * (`navigation.menus.json` lists what each profile gets).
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

/** The club's public site (its address: `frontConfig().siteUrl`). */
export interface NavSite {
  kind: "site";
  label: string;
  id: string;
}

export type NavEntry = NavLink | NavTitle | NavSeparator | NavSite;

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
        separator,
        { kind: "site", label: "Site du club", id: "clubSiteLink" },
      ],
    },
    {
      label: "Aide",
      id: "helpMenu",
      entries: [
        // The guided tours of the real pages (`?visite=1` starts them, see PageTour.vue).
        title("Visites guidées"),
        link("Découvrir QuestMaster", "/?visite=1", { id: "tourDashboard" }),
        link("Poster une annonce (MJ)", "/annonce/?visite=1", {
          id: "tourPostGame",
          requires: "poster",
        }),
        separator,
        link("Commandes Discord", "/aide/commandes-discord/", { icon: "ph-discord-logo" }),
      ],
    },
  ];
}
