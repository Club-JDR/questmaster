/**
 * The help centre (`/aide/`): the club's FAQ, QuestMaster's user guide and the rules, one search for all.
 * The words of its sources and audiences, and its articles grouped as the pages show them.
 */

import type { Schemas } from "@shared/api/client";

export type HelpSummary = Schemas["HelpArticleSummary"];

export const SOURCE_LABELS: Record<HelpSummary["source"], string> = {
  faq: "Vie du club",
  guide: "Utiliser QuestMaster",
  rules: "Règlement",
};

/**
 * The audience sorts and labels; « Tout le monde » shows no badge. The admins' guide is sent to the
 * admins alone (the API leaves it out for the others).
 */
export const AUDIENCE_LABELS: Record<HelpSummary["audience"], string> = {
  all: "Tout le monde",
  player: "Joueur·euses",
  gm: "MJ",
  admin: "Admins",
};

/** Shortest question searched (the API finds nothing under it). */
export const HELP_SEARCH_MIN_LENGTH = 2;

/** An article's page. */
export function helpPath(slug: string): string {
  return `/aide/${slug}/`;
}

/** Where an article is read: its page, or its place in the rules for an article of the rules. */
export function articlePath(article: Pick<HelpSummary, "slug" | "source" | "link_path">): string {
  return article.source === "rules" && article.link_path ? article.link_path : helpPath(article.slug);
}

/** The three guides of `/aide/`, each read whole: the members' FAQ, the GMs' guide, the admins'. */
export type HelpGuide = "faq" | "mj" | "admin";

export const GUIDES: readonly { key: HelpGuide; label: string; icon: string }[] = [
  { key: "faq", label: "FAQ", icon: "ph-users-three" },
  { key: "mj", label: "Guide des MJ", icon: "ph-crown" },
  { key: "admin", label: "Guide des admins", icon: "ph-shield-star" },
];

/** The guide an article is read in, by its audience. */
export function guideOf(audience: HelpSummary["audience"]): HelpGuide {
  if (audience === "gm") return "mj";
  if (audience === "admin") return "admin";
  return "faq";
}

export interface HelpGroup {
  source: HelpSummary["source"];
  label: string;
  categories: { name: string; articles: HelpSummary[] }[];
}

/**
 * The articles by source (FAQ first), then by category in the order of their first article. The
 * rules' articles are left out: they have their own page, and come up only in searches.
 *
 * @param articles - The published articles, in the API's order.
 * @returns One group per source holding articles.
 */
export function groupArticles(articles: readonly HelpSummary[]): HelpGroup[] {
  const groups: HelpGroup[] = [];
  for (const source of ["faq", "guide"] as const) {
    const categories: HelpGroup["categories"] = [];
    for (const article of articles.filter((a) => a.source === source)) {
      let category = categories.find((c) => c.name === article.category);
      if (!category) {
        category = { name: article.category, articles: [] };
        categories.push(category);
      }
      category.articles.push(article);
    }
    if (categories.length) groups.push({ source, label: SOURCE_LABELS[source], categories });
  }
  return groups;
}
