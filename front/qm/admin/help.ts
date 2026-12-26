/**
 * The help centre's admin section (`help.manage`): its articles, their order, the search's
 * settings. The limits are the service's (`HELP_*` in config/constants.py).
 */

import type { Schemas } from "@shared/api/client";

export type HelpArticleAdmin = Schemas["HelpArticleAdmin"];

export const HELP_LIMITS = {
  slug: 80,
  title: 200,
  summary: 500,
  body: 4000,
  category: 60,
  link: 200,
  wordings: 30,
  wording: 100,
  related: 6,
  synonyms: 4000,
} as const;

/** One wording per line, trimmed, the empty lines dropped. */
export function lines(text: string): string[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

/** Rows (the FAQ's, the rules' articles) with one moved up (-1) or down (+1): their ids, in the new order. */
export function moved(articles: readonly { id: number }[], id: number, step: -1 | 1): number[] {
  const ids = articles.map((article) => article.id);
  const from = ids.indexOf(id);
  const to = from + step;
  if (from < 0 || to < 0 || to >= ids.length) return ids;
  const reordered = [...ids];
  reordered[from] = ids[to]!;
  reordered[to] = ids[from]!;
  return reordered;
}
