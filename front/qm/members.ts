/**
 * Member profiles (`/membres/<id>/`, one's own at `/profil/`): their address,
 * their sections (`?onglet=`) and the French wording of the kudos' refusals.
 */

import type { LocationQuery } from "vue-router";

import { actionError } from "./gameDetails";

/** A member's profile page. */
export function memberPath(id: string): string {
  return `/membres/${id}/`;
}

export type ProfileSection =
  | "parties"
  | "envies"
  | "remerciements"
  | "badges"
  | "statistiques"
  | "entourage"
  | "recherches"
  | "annonces";

export interface SectionTab {
  id: ProfileSection;
  label: string;
  icon: string;
}

/** The profile's sections, menu order; the first one is the default. */
export const PROFILE_SECTIONS: readonly SectionTab[] = [
  { id: "parties", label: "Parties en cours", icon: "ph-dice-five" },
  { id: "envies", label: "Envies de jeu", icon: "ph-heart" },
  { id: "remerciements", label: "Remerciements", icon: "ph-thumbs-up" },
  { id: "badges", label: "Badges", icon: "ph-trophy" },
  { id: "statistiques", label: "Statistiques", icon: "ph-chart-pie-slice" },
  { id: "entourage", label: "Entourage", icon: "ph-users-three" },
];

/** One's own settings, on one's own profile only: nobody else sees them. */
export function privateSections(isGm: boolean): readonly SectionTab[] {
  const searches: SectionTab = { id: "recherches", label: "Mes recherches", icon: "ph-bookmark-simple" };
  const games: SectionTab = { id: "annonces", label: "Mes annonces par défaut", icon: "ph-crown" };
  return isGm ? [searches, games] : [searches];
}

/** The section a query asks for among the ones on show, the first one when it names none. */
export function sectionFrom(query: LocationQuery, tabs: readonly SectionTab[]): ProfileSection {
  const asked = query.onglet;
  return tabs.find((tab) => tab.id === asked)?.id ?? "parties";
}

/** A section's query: the page's, `onglet` left out for the first one. */
export function sectionQuery(query: LocationQuery, section: ProfileSection): LocationQuery {
  const { onglet: _dropped, ...rest } = query;
  return section === "parties" ? rest : { ...rest, onglet: section };
}

/** The orders of a kudos list (the API's `sort`), worded for the select. */
export const KUDOS_SORTS = [
  { id: "date", label: "Les plus récents" },
  { id: "game", label: "Par annonce" },
  { id: "member", label: "Par membre" },
] as const;
export type KudosSort = (typeof KUDOS_SORTS)[number]["id"];

/** The kudos lists of one's own profile (`?liste=`): received first. */
export type KudosTab = "recus" | "envoyes";
export function kudosTabFrom(query: LocationQuery): KudosTab {
  return query.liste === "envoyes" ? "envoyes" : "recus";
}

/** The most characters of a kudos' message (the API checks it too). */
export const KUDOS_MESSAGE_MAX = 2000;

/** A kudos write's failure, in French. */
export function kudosError(error: unknown, fallback: string): string {
  return actionError(error, fallback, {
    NOT_TABLEMATE: "Vous n'avez pas encore joué cette partie ensemble.",
    KUDOS_ALREADY_GIVEN: "Vous avez déjà laissé un pouce pour cette partie.",
    SELF_KUDOS: "Vous ne pouvez pas vous laisser un pouce.",
    MESSAGE_TOO_LONG: `Le message dépasse ${KUDOS_MESSAGE_MAX} caractères.`,
    RATE_LIMITED: "Trop de pouces d'un coup : réessayez dans quelques minutes.",
    VIEWING_AS: "Les pouces d'un membre ne se modifient pas en l'incarnant.",
  });
}
