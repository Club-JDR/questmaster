/**
 * The moderation log's infractions: severity levels (`INFRACTION_SEVERITY_LABELS`),
 * the article breached and how (a breach of its sanctions table), the sanction the table plans,
 * the post of the moderation forum it is linked to, and the form shared by the create and edit
 * pages.
 */

import { ApiError, apiGet, type Schemas } from "@shared/api/client";
import { toParisInput } from "@shared/format";

export type Infraction = Schemas["Infraction"];
export type CitedArticle = Schemas["CitedRuleArticle"];
export type SanctionPlan = Schemas["SanctionPlan"];
export type ModerationPost = Schemas["ModerationPost"];

/** The rules whose articles an infraction may name, in their order. */
const RULES_DOCUMENTS = ["general", "gm"] as const;

/** A document in force, and its articles as a choice. */
export interface RuleChoices {
  name: string;
  articles: { id: number; name: string; breaches: { id: string; label: string }[] }[];
}

/**
 * An article's name: « Article 3 – Respect ».
 *
 * @param article - Its number (`label`) and title.
 * @param article.label - « Article 3 », « Article MJ3 ».
 * @param article.title - Its title.
 * @returns The name.
 */
export function articleName(article: { label: string; title: string }): string {
  return `${article.label} – ${article.title}`;
}

/**
 * What an infraction names: the article as it read then, else the text typed before the rules
 * were in QuestMaster.
 *
 * @param infraction - The infraction.
 * @returns The name, or null.
 */
export function citedName(infraction: Infraction): string | null {
  const cited = infraction.cited_article;
  if (!cited) return infraction.rule_article;
  return cited.breach ? `${articleName(cited)} · ${cited.breach.label}` : articleName(cited);
}

/**
 * The articles in force, per document (a document never published is left out).
 *
 * @returns The choices.
 */
export async function loadRuleChoices(): Promise<RuleChoices[]> {
  const pages = await Promise.all(
    RULES_DOCUMENTS.map((document) =>
      apiGet("/rules/{document}/", { document }).catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }),
    ),
  );
  return pages
    .filter((page) => page !== null)
    .map((page) => ({
      name: page.name,
      articles: page.articles.map((a) => ({
        id: a.id,
        name: articleName(a),
        breaches: a.breaches.map(({ id, label }) => ({ id, label })),
      })),
    }));
}

/**
 * What the sanctions table plans if a member breaches an article that way once more.
 *
 * @param userId - The member.
 * @param articleId - An article in force.
 * @param breachId - A breach of its table.
 * @returns The plan.
 * @throws {ApiError} When the rules in force have no such breach.
 */
export function loadSanctionPlan(userId: string, articleId: number, breachId: string): Promise<SanctionPlan> {
  return apiGet("/users/{userId}/sanction-plan/", { userId }, { article_id: articleId, breach_id: breachId });
}

/**
 * The posts an infraction against a member may be linked to: theirs first.
 *
 * @param userId - The member.
 * @returns The posts.
 */
export function loadModerationPosts(userId: string): Promise<ModerationPost[]> {
  return apiGet("/users/{userId}/moderation-posts/", { userId });
}

/**
 * A post as the picker names it: « [Modo] Loup (archivé) · tâche « Insulte » ».
 *
 * @param post - The post.
 * @returns Its name.
 */
export function postName(post: ModerationPost): string {
  const archived = post.archived ? " (archivé)" : "";
  return post.todo ? `${post.name}${archived} · tâche « ${post.todo.title} »` : `${post.name}${archived}`;
}

/** Severity → label, in display order (note, reminder, warning). */
export const SEVERITY_LABELS: Record<number, string> = {
  0: "Note",
  1: "Rappel à l'ordre",
  2: "Avertissement",
};

export const SEVERITIES = [0, 1, 2];

/** A new infraction's default severity (a reminder). */
export const DEFAULT_SEVERITY = 1;

/**
 * The badge class of a severity (note info, reminder warning, warning error).
 *
 * @param severity - The severity level.
 * @returns The DaisyUI badge modifier.
 */
export function severityBadge(severity: number): string {
  if (severity === 0) return "badge-info";
  if (severity === 1) return "badge-warning";
  return "badge-error";
}

export interface InfractionForm {
  ruleArticleId: number | null;
  ruleBreachId: string | null;
  severity: number;
  reason: string;
  messageLink: string;
  /** Its post of the moderation forum; the link then leads to it. */
  moderationPostId: string | null;
  /** The task it comes from. */
  todoId: number | null;
  /** `datetime-local`, Paris wall clock; blank = now. */
  createdAt: string;
}

/**
 * The form's values: from an infraction, or blank.
 *
 * @param infraction - The edited infraction, or null.
 * @param todoId - The task a new infraction comes from (`?tache=`), if any.
 * @returns The form.
 */
export function toInfractionForm(infraction: Infraction | null, todoId: number | null = null): InfractionForm {
  return {
    ruleArticleId: infraction?.cited_article?.id ?? null,
    ruleBreachId: infraction?.cited_article?.breach?.id ?? null,
    severity: infraction?.severity ?? DEFAULT_SEVERITY,
    reason: infraction?.reason ?? "",
    messageLink: infraction?.moderation_post_id ? "" : (infraction?.message_link ?? ""),
    moderationPostId: infraction?.moderation_post_id ?? null,
    todoId: infraction ? (infraction.todo?.id ?? null) : todoId,
    createdAt: infraction ? toParisInput(infraction.created_at) : "",
  };
}

/**
 * The API body (offset-less dates are Europe/Paris wall clock for this endpoint).
 *
 * @param form - The form's values.
 * @returns The body of `POST /users/<id>/infractions/` or `PATCH /infractions/<id>/`.
 */
export function infractionBody(form: InfractionForm): Schemas["InfractionWrite"] {
  return {
    reason: form.reason.trim(),
    severity: form.severity as Schemas["InfractionWrite"]["severity"],
    rule_article_id: form.ruleArticleId,
    rule_breach_id: form.ruleArticleId === null ? null : form.ruleBreachId,
    message_link: form.moderationPostId ? null : form.messageLink.trim() || null,
    moderation_post_id: form.moderationPostId,
    todo_id: form.todoId,
    created_at: form.createdAt || null,
  };
}

/** Wordings of the fields the API may refuse. */
export const INFRACTION_ERRORS: Record<string, string> = {
  reason: "Une raison est requise.",
  severity: "Niveau de gravité inconnu.",
  rule_article_id: "Cet article n'est plus dans le règlement en vigueur.",
  rule_breach_id: "Ce manquement n'est plus dans le règlement en vigueur.",
  message_link: "Le lien doit être une adresse https://.",
  moderation_post_id: "Ce post n'est pas dans le forum de modération : relisez les salons Discord dans les paramètres.",
  todo_id: "Cette tâche n'existe plus ou concerne quelqu'un d'autre.",
  created_at: "La date est invalide.",
};
