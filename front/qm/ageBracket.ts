/**
 * Age brackets: their French wording, the choices a member or the staff has, and
 * the refusals. Never an exact age.
 */

import type { Schemas } from "@shared/api/client";

import { actionError } from "./gameDetails";

export type AgeBracket = NonNullable<Schemas["AgeBracket"]["bracket"]>;

/** Same words as `AGE_BRACKET_LABELS` (config/constants.py). */
export const AGE_LABELS: Record<AgeBracket, string> = {
  "15-17": "15-17 ans",
  "18+": "18 ans et plus",
  "18-24": "18-24 ans",
  "25-34": "25-34 ans",
  "35-44": "35-44 ans",
  "45+": "45 ans et plus",
};

/** What a member may choose for themselves; entering or leaving 15-17 only asks the admins. */
export function ownChoices(bracket: AgeBracket | null): readonly AgeBracket[] {
  return bracket === "15-17" ? STAFF_CHOICES : (Object.keys(AGE_LABELS) as AgeBracket[]);
}

/** What whoever welcomes a member records. */
export const STAFF_CHOICES = ["15-17", "18+"] as const;
export type StaffBracket = (typeof STAFF_CHOICES)[number];

/** The staff's choice a bracket falls in: a finer one is an adult's. */
export function staffBracket(bracket: AgeBracket | null): StaffBracket | null {
  return bracket === null || bracket === "15-17" ? bracket : "18+";
}

/** A refused write, in French. */
export function ageError(error: unknown): string {
  return actionError(error, "L'enregistrement a échoué. Réessayez.", {
    AGE_BRACKET_PENDING: "Les admins vérifient déjà votre demande.",
    OWN_AGE_BRACKET: "Votre propre tranche se modifie sur votre profil, ou par quelqu'un d'autre.",
    VIEWING_AS: "Quittez l'incarnation pour modifier ces infos.",
  });
}
