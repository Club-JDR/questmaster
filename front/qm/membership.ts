/**
 * Joining the club (`/adherer/`): the words of the membership page, from the API's
 * codes (never its messages), and what HelloAsso's return URL says.
 */

import { ApiError, type Schemas } from "@shared/api/client";

export type MembershipOverview = Schemas["MembershipOverview"];
export type OwnMembership = Schemas["OwnMembership"];
export type MembershipReason = MembershipOverview["reasons"][number];

/** Why a member may not join, in the club's words. */
export const REASON_TEXT: Record<MembershipReason, string> = {
  NO_BADGE:
    "L'adhésion est ouverte aux membres qui ont déjà joué sur notre serveur : inscrivez-vous à une première partie, puis revenez nous voir.",
  RECENT_INFRACTION:
    "L'adhésion n'est pas possible pour le moment, à la suite d'un avertissement récent de la modération. Contactez le bureau si vous avez une question.",
};

/** The member's membership status, as a sentence. */
export const STATUS_TEXT: Record<OwnMembership["status"], string> = {
  pending: "Votre paiement n'est pas encore confirmé par HelloAsso.",
  active: "Vous êtes adhérent·e cette saison. Merci !",
  expired: "Votre adhésion est arrivée à son terme.",
  cancelled: "Votre adhésion a été annulée.",
  refunded: "Votre adhésion a été remboursée.",
};

/** Messages of a refused checkout, by API code. */
const CHECKOUT_ERRORS: Record<string, string> = {
  MEMBERSHIP_CLOSED: "Les adhésions ne sont pas ouvertes en ce moment.",
  ALREADY_MEMBER: "Vous êtes déjà adhérent·e cette saison.",
  PAYMENT_PROVIDER_ERROR: "HelloAsso ne répond pas pour le moment. Réessayez dans quelques minutes.",
  VIEWING_AS: "Le paiement n'est pas possible en consultant le compte d'un membre.",
  PLAYER_ROLE_LOST: "Votre compte n'a plus le rôle Joueur sur le serveur Discord.",
  RATE_LIMITED: "Trop de tentatives de paiement d'un coup : réessayez dans quelques minutes.",
};

const FIELD_ERRORS: Record<string, string> = {
  first_name: "Indiquez votre prénom.",
  last_name: "Indiquez votre nom.",
  email: "Indiquez une adresse e-mail valide.",
  accepts_rules: "Acceptez le règlement intérieur pour adhérer.",
  donation_cents: "Ce montant de don n'est pas accepté.",
};

/** HelloAsso refuses names it takes for placeholders ("Test", repeated letters…). */
const REFUSED_FIELD_ERRORS: Record<string, string> = {
  first_name: "HelloAsso refuse ce prénom : indiquez votre prénom réel.",
  last_name: "HelloAsso refuse ce nom : indiquez votre nom réel.",
  email: "HelloAsso refuse cette adresse e-mail : indiquez-en une autre.",
};

/**
 * Say why a checkout could not open.
 *
 * @param error - What `POST /memberships/me/checkout/` threw.
 * @returns The message to show.
 */
export function checkoutError(error: unknown): string {
  if (!(error instanceof ApiError)) return "Le paiement n'a pas pu démarrer. Réessayez.";
  if (error.code === "MEMBERSHIP_NOT_ELIGIBLE") {
    const reasons = (error.details.reasons as MembershipReason[] | undefined) ?? [];
    return reasons.map((reason) => REASON_TEXT[reason]).join(" ") || CHECKOUT_ERRORS.MEMBERSHIP_CLOSED!;
  }
  if (error.code === "PAYER_REFUSED") {
    const { field } = error.details;
    return (typeof field === "string" && REFUSED_FIELD_ERRORS[field]) || "HelloAsso refuse ces informations.";
  }
  if (error.code === "VALIDATION_ERROR") {
    const { field, fields } = error.details;
    const named = [
      ...(typeof field === "string" ? [field] : []),
      ...(fields && typeof fields === "object" ? Object.keys(fields) : []),
    ];
    const known = named.find((name) => FIELD_ERRORS[name]);
    return known ? FIELD_ERRORS[known]! : "Les informations saisies sont invalides.";
  }
  return CHECKOUT_ERRORS[error.code] ?? "Le paiement n'a pas pu démarrer. Réessayez.";
}

const EUROS = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });

/**
 * Format a price in euro cents.
 *
 * @param cents - Amount in cents.
 * @returns E.g. « 15,00 € ».
 */
export function formatPrice(cents: number): string {
  return EUROS.format(cents / 100);
}

/** What HelloAsso's return URL says (`checkoutIntentId`, `code`). */
export interface CheckoutReturn {
  /** The checkout to re-read, or null when the URL names none. */
  intentId: number | null;
  /** HelloAsso refused the payment (it is not authoritative: the API decides). */
  refused: boolean;
}

/**
 * Read HelloAsso's return query.
 *
 * @param query - The route's query.
 * @returns The checkout it names, and whether HelloAsso said it was refused.
 */
export function parseCheckoutReturn(query: Record<string, unknown>): CheckoutReturn {
  const raw = Array.isArray(query.checkoutIntentId) ? query.checkoutIntentId[0] : query.checkoutIntentId;
  const intentId = typeof raw === "string" && /^\d+$/.test(raw) ? Number(raw) : null;
  return { intentId, refused: query.code === "refused" };
}

/** A membership status, as the admin list names it. */
export const STATUS_LABELS: Record<OwnMembership["status"], string> = {
  pending: "Paiement en attente",
  active: "Active",
  expired: "Expirée",
  cancelled: "Annulée",
  refunded: "Remboursée",
};

/**
 * A price as the admin types it back (the inverse of `parsePrice`).
 *
 * @param cents - Amount in cents.
 * @returns E.g. « 15,00 ».
 */
export function priceInput(cents: number): string {
  return (cents / 100).toFixed(2).replace(".", ",");
}

/**
 * Read a price typed in euros (« 15 », « 15,50 »).
 *
 * @param typed - What the admin typed.
 * @returns The amount in cents, or null when it is not a positive amount.
 */
export function parsePrice(typed: string): number | null {
  const normalized = typed.trim().replace(/\s|€/g, "").replace(",", ".");
  if (!/^\d+(\.\d{1,2})?$/.test(normalized)) return null;
  const cents = Math.round(Number(normalized) * 100);
  return cents > 0 ? cents : null;
}

/** An amount typed in euros, zero allowed (a manual entry may be free). */
export function parseAmount(typed: string): number | null {
  const normalized = typed.trim().replace(/\s|€/g, "").replace(",", ".");
  if (normalized === "") return 0;
  if (!/^\d+(\.\d{1,2})?$/.test(normalized)) return null;
  return Math.round(Number(normalized) * 100);
}

/** How a membership was paid, as the admin list says it. */
export const PAYMENT_METHOD_LABELS: Record<string, string> = {
  helloasso: "HelloAsso",
  cash: "Espèces",
  cheque: "Chèque",
  transfer: "Virement",
};

/** The steps of joining, in order (the page's progress list). */
export const JOIN_STEPS = ["L'adhésion", "Conditions", "Coordonnées", "Don", "Récapitulatif"] as const;

/** The step of each field the API may refuse, to send the member back to it. */
const FIELD_STEPS: Record<string, number> = {
  accepts_rules: 1,
  first_name: 2,
  last_name: 2,
  email: 2,
  donation_cents: 3,
};

/**
 * The step to go back to after a refused checkout.
 *
 * @param error - What `POST /memberships/me/checkout/` threw.
 * @returns The index in `JOIN_STEPS` of the refused field, or null to stay on the summary.
 */
export function checkoutErrorStep(error: unknown): number | null {
  if (!(error instanceof ApiError)) return null;
  const { field, fields } = error.details;
  const named = [
    ...(typeof field === "string" ? [field] : []),
    ...(fields && typeof fields === "object" ? Object.keys(fields) : []),
  ];
  const step = named.map((name) => FIELD_STEPS[name]).find((index) => index !== undefined);
  return step ?? null;
}

/** Donations offered in one click, in cents (0: none), as on HelloAsso's own forms. */
export const DONATION_PRESETS = [0, 500, 1000, 2000] as const;

/**
 * Read a donation typed in euros: empty is no donation.
 *
 * @param typed - What the member typed.
 * @param maxCents - The largest donation the API accepts.
 * @returns The amount in cents, or null when it is not a valid amount.
 */
export function parseDonation(typed: string, maxCents: number): number | null {
  if (!typed.trim()) return 0;
  const cents = parsePrice(typed);
  return cents !== null && cents <= maxCents ? cents : null;
}
