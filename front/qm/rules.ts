/**
 * The club's rules (`/reglement/`, `/reglement/mj/`): two documents, each page and admin page
 * picking one by its route's `meta.rulesDocument`. The limits are the service's (`RULE_*` in
 * config/constants.py). A member accepts the general rules before registering to a game, a GM
 * the GMs' before publishing an announcement. Under each article, its sanctions table: the ways of
 * breaching it, each with its successive sanctions.
 */

import { reactive } from "vue";
import type { RouteLocationNormalizedLoaded } from "vue-router";

import { apiSend, type Schemas } from "@shared/api/client";

export type RulesDocument = Schemas["RulesPage"]["document"];
export type RuleArticle = Schemas["RuleArticle"];
export type RuleBreach = Schemas["RuleBreach"];
export type PublishedBreach = Schemas["RuleBreachPublished"];
export type SanctionLevel = PublishedBreach["steps"][number]["level"];

export const RULES: Record<RulesDocument, { name: string; tab: string; path: string; admin: string }> = {
  general: { name: "Règlement du Club JDR", tab: "Règlement du Club", path: "/reglement/", admin: "/admin/reglement/" },
  gm: { name: "Règlement des MJ", tab: "Règlement des MJ", path: "/reglement/mj/", admin: "/admin/reglement/mj/" },
};

export const RULE_LIMITS = { emoji: 16, title: 150, summary: 1000, body: 4000, articles: 30 } as const;

/** A sanctions table's limits (`RULE_BREACH*`, `RULE_SANCTION*` in config/constants.py). */
export const BREACH_LIMITS = { breaches: 10, label: 150, steps: 4, detail: 60 } as const;

/** A sanction's levels, the least severe first (`SANCTION_LEVELS`). */
export const SANCTION_LEVELS: Record<SanctionLevel, string> = {
  reminder: "Rappel à l'ordre",
  warning: "Avertissement",
  role: "Retrait du rôle Joueur·euses",
  kick: "Kick",
  ban: "Ban",
};

/**
 * A sanction's colour, by its gravity: a warning or the role taken away in amber, an exclusion
 * in red (the level's name says it too).
 *
 * @param level - The sanction's level.
 * @returns The text classes.
 */
export function sanctionClass(level: SanctionLevel): string {
  if (level === "kick" || level === "ban") return "text-error-accent";
  if (level === "reminder") return "";
  return "text-warning-accent";
}

/** The document a route shows (the general rules unless it says otherwise). */
export function rulesDocumentOf(route: RouteLocationNormalizedLoaded): RulesDocument {
  return route.meta.rulesDocument ?? "general";
}

/** What the member accepted since the session was loaded (its `rules_to_accept` stays as it was). */
const acceptedSince = reactive(new Set<RulesDocument>());

/**
 * Whether the member has still to accept a document.
 *
 * @param user - The session's user, or null.
 * @param document - Which rules.
 * @returns True when the session asks for it and it was not accepted since.
 */
export function mustAccept(
  user: { rules_to_accept: readonly RulesDocument[] } | null | undefined,
  document: RulesDocument,
): boolean {
  return !!user?.rules_to_accept.includes(document) && !acceptedSince.has(document);
}

/**
 * Accept a document's version in force.
 *
 * @param document - Which rules.
 * @throws {ApiError} When the API refuses (not published, viewing as a member).
 */
export async function acceptRules(document: RulesDocument): Promise<void> {
  await apiSend("post", "/rules/{document}/acceptance/", { document });
  acceptedSince.add(document);
}

/** Test helper: forget what was accepted. */
export function resetAcceptedRules(): void {
  acceptedSince.clear();
}
