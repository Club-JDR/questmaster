/**
 * The pages whose guided tour the help centre offers: an article whose `link`
 * is one of them shows a "Visite guidée" button next to "Y aller". Kept apart
 * from `tours.ts` so the help pages do not load the tours' text.
 *
 * The home dashboard is left out: its tour is in the "Aide" menu, and "/" is
 * also the link of articles it does not explain.
 */

import type { Schemas } from "@shared/api/client";

import { activeSection, ADMIN_GROUPS, canOpen } from "./admin/sections";
import { isAllowed, type Requirement, showsAdmin } from "./navigation";

/** The paths of the pages that play their tour on `?visite=1` (see `PageTour.vue`). */
export const HELP_TOUR_PAGES: readonly string[] = [
  "/annonce/",
  "/admin/",
  "/admin/infractions/",
  "/admin/games/",
  "/admin/channels/",
  "/admin/discord/",
  "/admin/memberships/",
  "/admin/projets/",
  "/admin/todo/",
  "/admin/gratitude/",
  "/admin/settings/",
  "/admin/site/posts/",
  "/admin/reglement/",
  "/admin/aide/",
  "/profil/",
  "/annonces/",
];

/**
 * The address that starts the tour of an article's page.
 *
 * @param linkPath - The article's `link_path` (a path, maybe with a query).
 * @returns The page's address with `visite=1`, or null when the page has no tour.
 */
export function tourLink(linkPath: string | null | undefined): string | null {
  if (!linkPath) return null;
  const url = new URL(linkPath, "https://questmaster.invalid");
  if (!HELP_TOUR_PAGES.includes(url.pathname)) return null;
  url.searchParams.set("visite", "1");
  return `${url.pathname}${url.search}${url.hash}`;
}

/** One tour of the list of tours (`/aide/visites/`). */
export interface TourEntry {
  label: string;
  /** What it shows, in a few words. */
  summary: string;
  /** Its page (with `?onglet=` for a profile's section): the key `tourDone.ts` records. */
  path: string;
  /** Who may open the page; an admin page is read from `admin/sections.json`. */
  requires?: Requirement;
}

export interface TourGroup {
  title: string;
  /** The admins' pages: shown to whoever opens them (`mayOpenTour`). */
  admin?: boolean;
  tours: TourEntry[];
}

/** Every page whose tour the list offers, by whom it is for. A game's pages have theirs too (a game is needed). */
export const TOUR_GROUPS: readonly TourGroup[] = [
  {
    title: "Pour tout le monde",
    tours: [
      { label: "Découvrir QuestMaster", summary: "Le tableau de bord, les annonces et les menus.", path: "/" },
      { label: "Les annonces", summary: "Chercher une partie, ses filtres et la carte d'une annonce.", path: "/annonces/" },
      { label: "Mon profil", summary: "Ce que montre votre profil, section par section.", path: "/profil/", requires: "user" },
      { label: "Mes envies de jeu", summary: "Dire aux MJ ce que vous aimeriez jouer.", path: "/profil/?onglet=envies", requires: "user" },
      { label: "Mes remerciements", summary: "Les pouces et les lettres reçus et donnés.", path: "/profil/?onglet=remerciements", requires: "user" },
      { label: "Mes recherches", summary: "Garder une recherche d'annonces et être prévenu·e.", path: "/profil/?onglet=recherches", requires: "user" },
    ],
  },
  {
    title: "Pour les MJ",
    tours: [
      { label: "Poster une annonce", summary: "Le formulaire, champ par champ, jusqu'à la publication.", path: "/annonce/", requires: "poster" },
      { label: "Mes annonces par défaut", summary: "Les valeurs qui préremplissent vos annonces.", path: "/profil/?onglet=annonces", requires: "gm" },
    ],
  },
  {
    title: "Pour les admins",
    admin: true,
    tours: [
      { label: "Le tableau de bord des admins", summary: "Ce qui vous attend, les rubriques et le menu Admin.", path: "/admin/" },
      { label: "À faire", summary: "La todo des admins, d'une nouvelle tâche aux rappels.", path: "/admin/todo/" },
      { label: "Projets", summary: "Suivre un projet, demander l'avis des admins, les statistiques.", path: "/admin/projets/" },
      { label: "Modération", summary: "Le journal des infractions et la fiche d'un membre.", path: "/admin/infractions/" },
      { label: "Annonces", summary: "Le ménage de début d'année et le message aux salons.", path: "/admin/games/" },
      { label: "Adhésions", summary: "De l'ouverture d'une saison à l'export.", path: "/admin/memberships/" },
      { label: "Lettres de gratitude", summary: "Une campagne, son écriture et sa distribution.", path: "/admin/gratitude/" },
      { label: "Actualités du site", summary: "Écrire, prévisualiser et publier un article.", path: "/admin/site/posts/" },
      { label: "Pages du site", summary: "Les pages du site et leurs sous-pages.", path: "/admin/site/pages/" },
      { label: "Accueil du site", summary: "Les textes de la page d'accueil du site.", path: "/admin/site/home/" },
      { label: "Aide", summary: "La FAQ et les guides, et ce que cherchent les membres.", path: "/admin/aide/" },
      { label: "Règlement", summary: "Le brouillon, les articles et la publication.", path: "/admin/reglement/" },
      { label: "Messages Discord", summary: "Les salons de publication et un message soigné.", path: "/admin/discord/" },
      { label: "Catégories de salons", summary: "Les catégories des salons de partie.", path: "/admin/channels/" },
      { label: "Paramètres", summary: "Ce que règle chaque partie des paramètres.", path: "/admin/settings/" },
    ],
  },
];

/**
 * Whether a reader may open a tour's page, and so see it in the list.
 *
 * @param tour - The tour.
 * @param admin - Whether it is an admins' page.
 * @param user - The reader, or null.
 * @returns True when its page is open to them.
 */
export function mayOpenTour(tour: TourEntry, admin: boolean, user: Schemas["User"] | null): boolean {
  if (!admin) return isAllowed({ kind: "link", label: tour.label, href: tour.path, requires: tour.requires }, user);
  if (tour.path === "/admin/") return showsAdmin(user);
  const section = ADMIN_GROUPS.flatMap((group) => group.sections).find((item) => item.href === activeSection(tour.path));
  return section ? canOpen(user, section.permission) : false;
}

/**
 * The address that starts a tour.
 *
 * @param tour - The tour.
 * @returns Its page with `visite=1`.
 */
export function startLink(tour: TourEntry): string {
  return `${tour.path}${tour.path.includes("?") ? "&" : "?"}visite=1`;
}
