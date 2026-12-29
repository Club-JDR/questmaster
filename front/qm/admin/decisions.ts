/** The admins' decisions: their rules and outcomes in words, an edit's body, a refusal in French. */
import { ApiError, type Schemas } from "@shared/api/client";

import { actionError } from "../gameDetails";
import { adminError } from "./lists";

export type Decision = Schemas["Decision"];
export type DecisionEdit = Schemas["DecisionEdit"];
export type DecisionChange = Schemas["DecisionChange"];
export type Choice = Decision["votes"][number]["choice"];
export type Outcome = NonNullable<Decision["outcome"]>;

export const SUBJECT_MAX = 120;
export const DETAIL_MAX = 1000;
export const LINK_MAX = 300;
export const REASON_MAX = 500;
export const DEFAULT_DAYS = 3;

export const MAJORITY_LABELS: Record<Decision["majority"], string> = {
  simple: "Majorité simple (plus de la moitié)",
  two_thirds: "Majorité des 2/3",
  three_quarters: "Majorité des 3/4",
  unanimity: "Unanimité",
};

/** The badge of a decision still voted on. */
export const OPEN = { label: "En cours", badge: "badge-info" };

export const OUTCOMES: Record<Outcome, { label: string; badge: string }> = {
  adopted: { label: "Actée", badge: "badge-success" },
  rejected: { label: "Rejetée", badge: "badge-error" },
  no_quorum: { label: "Sans suite", badge: "badge-warning" },
  cancelled: { label: "Annulée", badge: "badge-ghost" },
};

export const CHOICES: { value: Choice; label: string }[] = [
  { value: "for", label: "Pour" },
  { value: "against", label: "Contre" },
  { value: "abstain", label: "NSPP" },
];
export const CHOICE_LABELS = Object.fromEntries(CHOICES.map((c) => [c.value, c.label])) as Record<Choice, string>;

/** An edited field, in words. */
export const FIELD_LABELS: Record<DecisionEdit["changes"][number]["field"], string> = {
  subject: "Sujet",
  detail: "Ce qui est décidé",
  link: "Lien",
  ends_at: "Fin du vote",
  outcome: "Résultat",
};

export const FORMER = "Ancien membre";

/** The votes for or against a vote needs at least, in words (« 3 votes », « 1 vote »); 3 if it kept none. */
export function votesWords(count: number | null | undefined): string {
  const votes = count ?? 3;
  return `${votes} vote${votes > 1 ? "s" : ""}`;
}

/** What the edit form holds. */
export interface EditForm {
  /** Why the votes of a closed decision are corrected. */
  reason: string;
  subject: string;
  detail: string;
  link: string;
  /** Paris wall clock (`datetime-local`), open decisions only. */
  endsAt: string;
  /** Every known voter's choice, closed decisions only. */
  votes: Record<string, Choice>;
  resetVotes: boolean;
}

/** The known voters' choices of a decision (a deleted account's vote is left out: never edited). */
export function knownVotes(decision: Decision): Record<string, Choice> {
  return Object.fromEntries(decision.votes.filter((v) => v.user).map((v) => [v.user!.id, v.choice]));
}

function sameVotes(a: Record<string, Choice>, b: Record<string, Choice>): boolean {
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length && keys.every((key) => a[key] === b[key]);
}

/**
 * The body of `PUT /decisions/<id>/`: an open decision's changed text and end, or a closed
 * one's votes and why.
 *
 * @param decision - The decision as loaded.
 * @param form - The form.
 * @param endsAt - The decision's end as the form first showed it (Paris wall clock).
 * @returns The body, or null when nothing changed.
 */
export function editBody(decision: Decision, form: EditForm, endsAt: string): DecisionChange | null {
  if (decision.closed_at) {
    if (sameVotes(form.votes, knownVotes(decision))) return null;
    const votes = Object.entries(form.votes).map(([user_id, choice]) => ({ user_id, choice }));
    return { votes, reason: form.reason.trim() };
  }
  const body: DecisionChange = {};
  if (form.subject.trim() !== decision.subject) body.subject = form.subject.trim();
  if (form.detail.trim() !== decision.detail) body.detail = form.detail.trim();
  if (form.link.trim() !== (decision.link ?? "")) body.link = form.link.trim();
  if (form.endsAt !== endsAt) body.ends_at = form.endsAt;
  if (form.resetVotes) body.reset_votes = true;
  return Object.keys(body).length ? body : null;
}

const BY_FIELD: Record<string, string> = {
  subject: `Il faut un sujet de ${SUBJECT_MAX} caractères au maximum.`,
  detail: `Dites ce qui est décidé, en ${DETAIL_MAX} caractères au maximum.`,
  link: "Le lien doit être une adresse https://.",
  ends_at: "La fin du vote doit tomber entre 24 heures et 30 jours après maintenant (une fois ouvert : à venir, 30 jours au plus).",
  reason: `Dites pourquoi vous corrigez les votes, en ${REASON_MAX} caractères au maximum.`,
  votes: "Un des votes est inconnu, ou n'est pas celui d'un·e admin : rechargez la page.",
};

/** A refused write on a decision, in French. */
export function decisionError(error: unknown): string {
  const fallback = "Impossible d'enregistrer. Réessayez.";
  if (error instanceof ApiError && error.code === "VALIDATION_ERROR") return adminError(error, BY_FIELD, fallback);
  return actionError(error, fallback, {
    DECISIONS_NO_CHANNEL: "Le salon des décisions n'est pas réglé (Paramètres) : rien n'a été posté.",
    DECISION_OPEN: "Ce vote est encore ouvert : rechargez la page.",
    DECISION_CLOSED: "Le vote vient de se terminer : rechargez la page pour en corriger les votes.",
    DECISION_CANCELLED: "Ce vote a été annulé : ses votes ne se corrigent pas.",
    DECISION_UNCHANGED: "Rien n'a changé.",
    ADMIN_REQUIRED: "Seul·es les admins gèrent les décisions.",
    VIEWING_AS: "Quittez l'incarnation pour agir sur les décisions.",
    NOT_FOUND: "Cette décision n'existe plus.",
  });
}
