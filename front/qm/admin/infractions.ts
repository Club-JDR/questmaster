/**
 * The moderation log's infractions: severity levels (`INFRACTION_SEVERITY_LABELS`),
 * and the form shared by the create and edit pages.
 */

import type { Schemas } from "@shared/api/client";
import { toParisInput } from "@shared/format";

export type Infraction = Schemas["Infraction"];

/** Severity → label, in the Jinja order (note, reminder, warning). */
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
  ruleArticle: string;
  severity: number;
  reason: string;
  messageLink: string;
  /** `datetime-local`, Paris wall clock; blank = now. */
  createdAt: string;
}

/**
 * The form's values: from an infraction, or blank.
 *
 * @param infraction - The edited infraction, or null.
 * @returns The form.
 */
export function toInfractionForm(infraction: Infraction | null): InfractionForm {
  return {
    ruleArticle: infraction?.rule_article ?? "",
    severity: infraction?.severity ?? DEFAULT_SEVERITY,
    reason: infraction?.reason ?? "",
    messageLink: infraction?.message_link ?? "",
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
    rule_article: form.ruleArticle.trim() || null,
    message_link: form.messageLink.trim() || null,
    created_at: form.createdAt || null,
  };
}

/** Wordings of the fields the API may refuse. */
export const INFRACTION_ERRORS: Record<string, string> = {
  reason: "Une raison est requise.",
  severity: "Niveau de gravité inconnu.",
  message_link: "Le lien doit être une adresse https://.",
  created_at: "La date est invalide.",
};
