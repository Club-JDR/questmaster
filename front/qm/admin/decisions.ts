/** What adopts an admins' decision, in words. */
import type { Schemas } from "@shared/api/client";

export const MAJORITY_LABELS: Record<Schemas["Decision"]["majority"], string> = {
  simple: "Majorité simple (plus de la moitié)",
  two_thirds: "Majorité des 2/3",
  three_quarters: "Majorité des 3/4",
  unanimity: "Unanimité",
};
