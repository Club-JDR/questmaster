/** What members say of themselves on their profile: the French wording of their gender and experience. */

import type { Schemas } from "@shared/api/client";

export type ProfileFacts = Schemas["ProfileFacts"];
export type Gender = NonNullable<ProfileFacts["gender"]>;

/** Same words as `GENDER_LABELS` (config/constants.py). */
export const GENDER_LABELS: Record<Gender, string> = {
  woman: "Femme",
  man: "Homme",
  non_binary: "Non-binaire",
  other: "Autre",
};

/** The slider's levels, 0 for none: same words as `EXPERIENCE_LABELS` (config/constants.py). */
export const EXPERIENCE_LEVELS = [
  "Non renseignée",
  "Débutant·e",
  "Quelques parties",
  "Habitué·e",
  "Expérimenté·e",
  "Vétéran·e",
] as const;
