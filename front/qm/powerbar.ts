/**
 * The header's quick search (`PowerBar.vue`): what it offers for what is typed.
 *
 * - Nothing typed: the running events, the member's saved searches, quick
 *   filters of the game list, a few pages and actions.
 * - A word: the games by name, then the events, systems and GMs of that name as
 *   filters of the list (`GET /search/`), members (their profile), badges (the
 *   leaderboard; their edit page for who manages them), the help centre's
 *   answers, pages, actions and admin sections.
 * - `clé:valeur`: the game list's filters, completed as in its own search;
 *   Enter opens the list with them. A filter here starts a new search.
 */

import type { Schemas } from "@shared/api/client";
import { fold, parseQuery, type SearchSchema } from "@shared/search/query";
import { suggest } from "@shared/search/suggest";

import { visibleGroups } from "./admin/sections";
import { eventColors, type EventColors } from "./eventColors";
import { memberPath } from "./members";
import { defaultFilters, filtersToQuery, readySearches, searchToFilters } from "./games";
import { buildMenus, isAllowed, mayPost, showsAdmin } from "./navigation";
import { searchHref, type SavedSearch } from "./savedSearches";

type User = Schemas["User"];

export type PaletteAction =
  | { kind: "go"; to: string }
  | { kind: "external"; href: string }
  | { kind: "complete"; text: string; caret: number }
  | { kind: "login" }
  | { kind: "logout" };

export interface PaletteItem {
  id: string;
  group: string;
  label: string;
  sub?: string;
  hint?: string;
  /** Phosphor icon class; an event shows its emoji instead. */
  icon: string;
  emoji?: string;
  colors?: EventColors;
  action: PaletteAction;
}

export interface PaletteContext {
  user: User | null;
  /** The game list's search fields (`gameSearchSchema`). */
  schema: SearchSchema;
  /** Every special event. */
  events: Schemas["SpecialEvent"][];
  saved: readonly SavedSearch[];
  /** `GET /search/`'s answer for the typed word, once in. */
  hits: Schemas["QuickSearch"] | null;
  caret: number;
  /** The public site's address. */
  siteUrl: string;
}

const STATUS_LABELS: Record<string, string> = {
  draft: "Brouillon",
  open: "Ouverte",
  closed: "Complète",
  archived: "Archivée",
};

/** Words a page is also found by. */
const PAGE_WORDS: Record<string, string> = {
  "/": "accueil agenda",
  "/annonces/": "parties liste",
  "/profil/": "moi badges trophées remerciements pouces entourage envies disponibilités âge genre expérience préférences réglages paramètres recherches",
  "/badges/classement/": "trophées leaderboard",
  "/calendrier/": "agenda sessions",
  "/stats/": "chiffres",
  "/systemes/": "jeux",
  "/vtts/": "foundry roll20 plateformes",
  "/aide/": "faq questions guide mode emploi",
  "/aide/commandes-discord/": "bot slash aide",
  "/aide/visites/": "visite guidée tutoriel découvrir prise en main",
};

interface Page {
  label: string;
  icon: string;
  to: string;
  external?: boolean;
}

const listHref = (query: Record<string, string>) => searchHref(new URLSearchParams(query).toString());

/** The pages a visitor may open, menu order. */
export function pagesFor(user: User | null, siteUrl: string): Page[] {
  const pages: Page[] = [
    { label: "Tableau de bord", icon: "ph-gauge", to: "/" },
    { label: "Annonces", icon: "ph-megaphone", to: "/annonces/" },
  ];
  for (const menu of buildMenus()) {
    for (const entry of menu.entries) {
      if (entry.kind === "link" && isAllowed(entry, user) && !entry.href.includes("?")) {
        pages.push({ label: entry.label, icon: entry.icon ?? "ph-arrow-right", to: entry.href });
      } else if (entry.kind === "site") {
        pages.push({ label: entry.label, icon: "ph-globe", to: `${siteUrl}/`, external: true });
      }
    }
  }
  if (user) {
    pages.push({ label: "Mon profil", icon: "ph-user-circle", to: "/profil/" });
  }
  return pages;
}

function pageItem(page: Page, index: number): PaletteItem {
  return {
    id: `page-${index}`,
    group: "Pages",
    label: page.label,
    hint: page.external ? "autre site" : page.to,
    icon: page.icon,
    action: page.external ? { kind: "external", href: page.to } : { kind: "go", to: page.to },
  };
}

function actionsFor(user: User | null): PaletteItem[] {
  const items: PaletteItem[] = [];
  if (mayPost(user)) {
    items.push({ id: "post", group: "Actions", label: "Poster une annonce", icon: "ph-plus-circle", action: { kind: "go", to: "/annonce/" } });
  }
  items.push(
    { id: "tour", group: "Actions", label: "Visite guidée de QuestMaster", icon: "ph-signpost", action: { kind: "go", to: "/?visite=1" } },
    user
      ? { id: "logout", group: "Actions", label: "Me déconnecter", icon: "ph-sign-out", action: { kind: "logout" } }
      : { id: "login", group: "Actions", label: "Me connecter (Discord)", icon: "ph-sign-in", action: { kind: "login" } },
  );
  return items;
}

/** Words an action is also found by. */
const ACTION_WORDS: Record<string, string> = {
  post: "nouvelle créer annonce",
  tour: "aide découvrir",
  logout: "déconnexion quitter",
  login: "connexion discord",
};

/** What an event item reads (a `SpecialEvent`, or a quick search's event). */
interface EventLike {
  id: number;
  name: string;
  emoji: string | null;
  color: number | null;
  active: boolean;
}

function eventItem(event: EventLike, group: string): PaletteItem {
  return {
    id: `event-${event.id}`,
    group,
    label: group === "Événement en cours" ? event.name : `Annonces : ${event.name}`,
    sub: event.active ? "Événement en cours : voir ses annonces" : "Événement terminé",
    icon: "ph-sparkle",
    emoji: event.emoji ?? undefined,
    colors: eventColors(event.color),
    action: { kind: "go", to: listHref({ event: String(event.id) }) },
  };
}

function savedItem(search: SavedSearch): PaletteItem {
  return {
    id: `saved-${search.id}`,
    group: "Mes recherches",
    label: search.name,
    icon: "ph-bookmark-simple",
    action: { kind: "go", to: searchHref(search.query) },
  };
}

function emptyItems(ctx: PaletteContext): PaletteItem[] {
  // « Annonces ouvertes », then the search bar's ready-made searches.
  const viewer = { drafts: false, member: Boolean(ctx.user), gm: Boolean(ctx.user?.is_gm) };
  const quick: PaletteItem[] = [
    { id: "q-open", group: "Requêtes rapides", label: "Annonces ouvertes", icon: "ph-megaphone", action: { kind: "go", to: "/annonces/" } },
    ...readySearches(viewer).map(({ id, label, icon, filters }) => ({
      id: `q-${id}`,
      group: "Requêtes rapides",
      label,
      icon,
      action: { kind: "go" as const, to: listHref(filtersToQuery({ ...defaultFilters(), ...filters })) },
    })),
  ];
  const pages = pagesFor(ctx.user, ctx.siteUrl)
    .filter((page) => ["/", "/calendrier/", "/stats/", "/profil/", "/badges/classement/"].includes(page.to))
    .map((page, index) => pageItem(page, index));
  return [
    ...ctx.events.filter((event) => event.active).map((event) => eventItem(event, "Événement en cours")),
    ...ctx.saved.map((search) => savedItem(search)),
    ...quick,
    ...pages,
    ...actionsFor(ctx.user),
  ];
}

const matches = (word: string, ...texts: (string | undefined)[]) =>
  texts.some((text) => text !== undefined && fold(text).includes(word));

/** Completions of the `clé:valeur` under the caret (the list's own suggestions). */
function completions(input: string, ctx: PaletteContext): PaletteItem[] {
  const parsed = parseQuery(input, ctx.schema);
  const token = parsed.tokens.find((t) => t.start <= ctx.caret && ctx.caret <= t.end);
  if (!token) return [];
  // A bare word: the filters it starts, not values (those come below, from the search).
  const groups = suggest(input, ctx.caret, ctx.schema).filter((group) => token.kind === "field" || group.title === "Filtres");
  return groups.flatMap((group) =>
    group.options.flatMap((option, index) => {
      const before = input.slice(0, option.start);
      const text = before + option.insert + input.slice(option.end).replace(/^\s+/, "");
      // A value typed in full already: nothing to complete.
      if (text.trim() === input.trim()) return [];
      return {
        id: `complete-${group.title}-${index}`,
        group: "Filtres des annonces",
        label: option.label,
        sub: option.description || undefined,
        hint: option.hint ?? "Tab",
        icon: "ph-funnel",
        action: { kind: "complete" as const, text, caret: (before + option.insert).length },
      };
    }),
  );
}

/** What the list's own search makes of the typed query, as a link (null if it reads as nothing valid). */
function listItem(input: string, ctx: PaletteContext): PaletteItem | null {
  const parsed = parseQuery(input, ctx.schema);
  if (parsed.errors.length || (!parsed.clauses.length && !parsed.text)) return null;
  const to = listHref(filtersToQuery(searchToFilters(parsed)));
  return {
    id: "list",
    group: "Annonces",
    label: parsed.clauses.length ? "Voir les annonces filtrées" : `Chercher « ${parsed.text} » dans les annonces`,
    sub: input.trim(),
    icon: "ph-magnifying-glass",
    action: { kind: "go", to },
  };
}

function hitItems(hits: Schemas["QuickSearch"], user: User | null): PaletteItem[] {
  const games = hits.games.map(
    (game): PaletteItem => ({
      id: `game-${game.slug}`,
      group: "Annonces",
      label: game.name,
      sub: [game.system, game.gm && `MJ ${game.gm}`].filter(Boolean).join(" · ") || undefined,
      hint: game.status === "open" ? undefined : STATUS_LABELS[game.status],
      icon: game.type === "campaign" ? "ph-books" : "ph-scroll",
      action: { kind: "go", to: `/annonces/${game.slug}/` },
    }),
  );
  const filters: PaletteItem[] = [
    ...hits.events.map((event) => eventItem(event, "Filtres des annonces")),
    ...hits.systems.map((system) => ({
      id: `system-${system.id}`,
      group: "Filtres des annonces",
      label: `Annonces en ${system.name}`,
      icon: "ph-cube",
      action: { kind: "go" as const, to: listHref({ system: String(system.id) }) },
    })),
    ...hits.gms.map((gm) => ({
      id: `gm-${gm.id}`,
      group: "Filtres des annonces",
      label: `Annonces de ${gm.name}`,
      icon: "ph-crown",
      action: { kind: "go" as const, to: listHref({ gm: gm.name }) },
    })),
  ];
  const members = hits.members.map((member) => ({
    id: `member-${member.id}`,
    group: "Membres",
    label: member.name,
    sub: "Voir son profil",
    icon: "ph-user-circle",
    action: { kind: "go" as const, to: memberPath(member.id) },
  }));
  const manages = Boolean(user?.is_admin || user?.permissions.includes("trophy.manage"));
  const badges = hits.trophies.map((trophy) => ({
    id: `trophy-${trophy.id}`,
    group: "Badges",
    label: trophy.name,
    sub: manages ? "Modifier le badge (admin)" : "Voir le classement",
    icon: "ph-trophy",
    action: {
      kind: "go" as const,
      to: manages ? `/admin/trophies/${trophy.id}/edit` : "/badges/classement/",
    },
  }));
  const help = hits.help.map((article) => ({
    id: `help-${article.slug}`,
    group: "Aide",
    label: article.title,
    sub: article.category,
    icon: "ph-lifebuoy",
    action: { kind: "go" as const, to: `/aide/${article.slug}/` },
  }));
  return [...games, ...filters, ...members, ...badges, ...help];
}

function namedItems(word: string, ctx: PaletteContext): PaletteItem[] {
  const pages = pagesFor(ctx.user, ctx.siteUrl)
    .map((page, index) => ({ page, item: pageItem(page, index) }))
    .filter(({ page }) => matches(word, page.label, PAGE_WORDS[page.to]))
    .map(({ item }) => item);
  const actions = actionsFor(ctx.user).filter((item) => matches(word, item.label, ACTION_WORDS[item.id]));
  const admin: PaletteItem[] = [];
  if (showsAdmin(ctx.user)) {
    if (matches(word, "admin tableau de bord")) {
      admin.push({ id: "admin", group: "Admin", label: "Tableau de bord admin", icon: "ph-gauge", action: { kind: "go", to: "/admin/" } });
    }
    for (const group of visibleGroups(ctx.user)) {
      for (const section of group.sections) {
        if (!matches(word, section.label, group.label, "admin")) continue;
        admin.push({
          id: `admin-${section.href}`,
          group: "Admin",
          label: section.label,
          sub: `Admin · ${group.label}`,
          icon: section.icon,
          action: { kind: "go", to: section.href },
        });
      }
    }
  }
  const saved = ctx.saved.filter((search) => matches(word, search.name)).map((search) => savedItem(search));
  return [...saved, ...pages, ...actions, ...admin];
}

/**
 * What the quick search offers for some input, grouped and in order.
 *
 * @param input - What is typed.
 * @param ctx - Who searches, the list's fields, the saved searches, the search's hits.
 * @returns The items, each with its group (consecutive items share a group).
 */
export function paletteItems(input: string, ctx: PaletteContext): PaletteItem[] {
  if (!input.trim()) return groupInOrder(emptyItems(ctx));
  const parsed = parseQuery(input, ctx.schema);
  const items = [...completions(input, ctx)];
  const list = listItem(input, ctx);
  if (list) items.push(list);
  const word = fold(parsed.text);
  if (!parsed.clauses.length && word.length >= 2) {
    if (ctx.hits) items.push(...hitItems(ctx.hits, ctx.user));
    items.push(...namedItems(word, ctx));
  }
  return groupInOrder(items);
}

/** Items of one group together, groups in their first item's order. */
function groupInOrder(items: PaletteItem[]): PaletteItem[] {
  const order: string[] = [];
  for (const item of items) if (!order.includes(item.group)) order.push(item.group);
  return order.flatMap((group) => items.filter((item) => item.group === group));
}

