/**
 * The club's rules (`/reglement/`, `/reglement/mj/`): two documents, each page and admin page
 * picking one by its route's `meta.rulesDocument`. The limits are the service's (`RULE_*` in
 * config/constants.py).
 */

import type { RouteLocationNormalizedLoaded } from "vue-router";

import type { Schemas } from "@shared/api/client";

export type RulesDocument = Schemas["RulesPage"]["document"];
export type RuleArticle = Schemas["RuleArticle"];

export const RULES: Record<RulesDocument, { name: string; tab: string; path: string; admin: string }> = {
  general: { name: "Règlement du Club JDR", tab: "Règlement du Club", path: "/reglement/", admin: "/admin/reglement/" },
  gm: { name: "Règlement des MJ", tab: "Règlement des MJ", path: "/reglement/mj/", admin: "/admin/reglement/mj/" },
};

export const RULE_LIMITS = { emoji: 16, title: 150, summary: 1000, body: 4000, articles: 30 } as const;

/** The document a route shows (the general rules unless it says otherwise). */
export function rulesDocumentOf(route: RouteLocationNormalizedLoaded): RulesDocument {
  return route.meta.rulesDocument ?? "general";
}
