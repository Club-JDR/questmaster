/**
 * QuestMaster's menus, and their "disabled until logged in / GM" rules
 * (`navigation.menus.json` lists what each profile gets), and the header's
 * "+ Annonce" rule (`mayPost`).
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

/** Whether the header shows "+ Annonce": a GM allowed to post. */
export function mayPost(user: User | null): boolean {
  return isAllowed(link("Poster une annonce", "/annonce/", { requires: "poster" }), user);
}

/** Capabilities used on Discord (`/accueillir`): alone, they open no admin page. */
const WITHOUT_PAGE = new Set(["member.welcome"]);

/** Whether the admin menu applies (admins, or a delegated capability with a page). */
export function showsAdmin(user: User | null): boolean {
  return user !== null && (user.is_admin || user.permissions.some((key) => !WITHOUT_PAGE.has(key)));
}

/**
 * The menus, after the header's "Annonces" link (the list, whose search
 * reaches one's own games and the events) and before its search and
 * "+ Annonce" button. The same for everyone: `isAllowed` disables what a
 * visitor may not follow.
 *
 * @returns The menus, in display order.
 */
export function buildMenus(): NavMenu[] {
  return [
    {
      label: "Informations",
      id: "infoMenu",
      entries: [
        link("Classement", "/badges/classement/", { id: "trophiesLeaderboardLink" }),
        link("Calendrier", "/calendrier/", { id: "calendarLink" }),
        link("Statistiques", "/stats/", { id: "statsLink" }),
        link("Réseau du club", "/stats/reseau/", { id: "networkLink", requires: "user" }),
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
        link("Toutes les visites", "/aide/visites/", { id: "tourList", icon: "ph-compass" }),
        separator,
        link("Centre d'aide", "/aide/", { icon: "ph-lifebuoy" }),
        link("Règlement", "/reglement/", { icon: "ph-scroll" }),
        link("Commandes Discord", "/aide/commandes-discord/", { icon: "ph-discord-logo" }),
      ],
    },
  ];
}
